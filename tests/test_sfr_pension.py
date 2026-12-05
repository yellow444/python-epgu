# SPDX-License-Identifier: Apache-2.0
import io
import json
from dataclasses import replace
from datetime import date, datetime, timezone
from email import policy
from email.parser import BytesParser
from uuid import UUID
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import httpx
import pytest

from epgu import TEST, EpguClient, ValidationError
from epgu.services.sfr import pension_delivery_meta, zird_meta
from epgu.services.sfr_pension import (
    AddressType,
    BankAccount,
    PensionApplicant,
    PensionDeliveryApplication,
    RussianAddress,
    RussianPassport,
    ZirdApplication,
    build_pension_bank_archive,
    build_pension_delivery_xml,
    build_zird_bank_archive,
)

GUID = UUID("12345678-0000-4000-8000-012345678901")
PREPARED = datetime(2026, 12, 3, 22, tzinfo=timezone.utc)
PERSON = PensionApplicant(
    "Учебный",
    "Иван",
    date(1980, 1, 1),
    "00000000000",
    RussianPassport("0000", "000000", date(2020, 1, 1), "Учебный орган"),
    phone="80000000000",
)
ADDRESS = RussianAddress("000000", "Учебная", AddressType.ACTUAL, city="Учебный", house="1")
BANK = BankAccount("Учебный банк", "00000000000000000000")
ZDP = PensionDeliveryApplication(PERSON, "Учебное отделение", ADDRESS, BANK, "М", True)
ZIRD = ZirdApplication(
    PERSON,
    "000",
    "Учебное отделение",
    (ADDRESS,),
    BANK,
    "000000000",
    "27",
    date(2026, 12, 4),
    delivery_address=replace(ADDRESS, house="2"),
)


@pytest.mark.parametrize(
    ("service_code", "frgu", "transport_ns", "business_namespace"),
    [
        (
            "10000000109",
            "10002953957",
            "urn://cmv.pfr.ru/zdp/1.0.1",
            "http://пф.рф/ВЗЛ/ЗДП/2016-04-15",
        ),
        ("60013502", "10002953957", "urn://iis.ecp.ru/zird/1.0.2", "http://пф.рф/ЗИРД/2025-05-01"),
    ],
)
def test_sfr_sends_service_specific_archive_after_reserving_id(
    service_code, frgu, transport_ns, business_namespace
):
    seen = []

    def handle(request):
        seen.append(request.url.path)
        if request.url.path == "/api/gusmev/order":
            body = json.loads(request.content)
            assert body["serviceCode"] == service_code
            assert body["targetCode"] == f"-{service_code}"
            return httpx.Response(200, json={"orderId": 42})
        assert request.url.path == "/api/gusmev/push/chunked"
        headers = f"Content-Type: {request.headers['Content-Type']}\r\n\r\n".encode()
        parts = BytesParser(policy=policy.default).parsebytes(headers + request.content)
        file = next(p for p in parts.iter_parts() if p.get_filename())
        with ZipFile(io.BytesIO(file.get_payload(decode=True))) as archive:
            assert set(archive.namelist()) == {f"trans_{GUID}.xml", f"req_{GUID}.xml"}
            transport = ET.fromstring(archive.read(f"trans_{GUID}.xml"))
            business = ET.fromstring(archive.read(f"req_{GUID}.xml"))
        assert transport.tag == f"{{{transport_ns}}}Request"
        assert transport.findtext("{*}FRGUTargetId") == frgu
        assert transport.findtext("{*}ApplicationFileName") == f"req_{GUID}.xml"
        assert (
            transport.findtext("{*}ExternalRegistrationData/{*}ExternalRegistrationNumber") == "42"
        )
        assert transport.findtext("{*}ExternalRegistrationData/{*}ExternalRegistrationDate") == (
            "2026-12-04"
        )
        assert transport.findtext("{*}SNILS") == PERSON.snils
        assert business.tag.startswith(f"{{{business_namespace}}}")
        if service_code == "10000000109":
            assert business.findtext(".//{*}НомерВнешний") == "42"
            assert business.findtext(".//{*}GUID") == str(GUID)
            assert business.findtext(".//{*}МестоДоставки") == "3"
            assert business.findtext(".//{*}СтраховойНомер") == "000-000-000 00"
        else:
            assert transport.get("AF") == "ЗИРД_2025-05-01"
            assert transport.find("{*}RegNum") is None
            assert business.findtext(".//{*}ТОСФР/{*}Код") == "000"
            assert business.findtext(".//{*}СНИЛС") == "000-000-000 00"
            assert business.findtext(".//{*}АдресДоставки/{*}Дом") == "2"
            assert business.find(".//{*}АдресДоставки/{*}ТипАдреса") is None
        return httpx.Response(200, json={"orderId": 42})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        with EpguClient("mock-token", env=TEST, client=http) as api:
            if service_code == "10000000109":
                meta = pension_delivery_meta("36401383000")
                order_id = api.create_order(meta)
                archive = build_pension_bank_archive(
                    ZDP,
                    okato="36401383000",
                    oktmo="45344000",
                    order_id=order_id,
                    request_id=GUID,
                    prepared_at=PREPARED,
                )
            else:
                meta = zird_meta("36401383000")
                order_id = api.create_order(meta)
                archive = build_zird_bank_archive(
                    ZIRD, order_id=order_id, request_id=GUID, registered_on=ZIRD.filled_on
                )
            result = api.push_chunked(meta.to_payload(), archive.to_bytes(), order_id=order_id)
    assert result["orderId"] == 42
    assert seen == ["/api/gusmev/order", "/api/gusmev/push/chunked"]


def test_sfr_checks_format_instead_of_guessing_missing_data():
    with pytest.raises(ValidationError, match="территориального"):
        replace(ZIRD, office_code="210504")
    with pytest.raises(ValidationError, match="уникальны"):
        replace(ZIRD, addresses=(ADDRESS, ADDRESS))
    with pytest.raises(ValidationError, match="первым числом"):
        replace(ZDP, delivery_from=date(2027, 1, 2))
    with pytest.raises(ValidationError, match="часовой пояс"):
        build_pension_delivery_xml(
            ZDP, order_id=42, request_id=GUID, prepared_at=PREPARED.replace(tzinfo=None)
        )
