# SPDX-License-Identifier: Apache-2.0
import io
from datetime import date
from uuid import UUID
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from epgu import ValidationError
from epgu.services.sfr import (
    PensionDeliveryTransport,
    build_pension_delivery_archive,
    pension_delivery_meta,
)


def test_pension_delivery_archive_matches_service_and_file_contract():
    meta = pension_delivery_meta("36")
    assert meta.service_code == "10000000109"
    assert meta.target_code == "-10000000109"
    request_id = UUID("12345678-0000-4000-8000-012345678901")
    documents = build_pension_delivery_archive(
        PensionDeliveryTransport("00000000000", "36401383000", "45344000", date(2026, 12, 3)),
        b"<mock-request/>",
        order_id=42,
        request_id=request_id,
    )
    with ZipFile(io.BytesIO(documents.to_bytes())) as archive:
        assert archive.namelist() == [f"trans_{request_id}.xml", f"req_{request_id}.xml"]
        transport = ET.fromstring(archive.read(f"trans_{request_id}.xml"))
        ns = {"sfr": "urn://cmv.pfr.ru/zdp/1.0.1", "cmv": "urn://cmv.pfr.ru/types/1.0.1"}
        assert transport.tag == "{urn://cmv.pfr.ru/zdp/1.0.1}Request"
        assert transport.findtext("sfr:FRGUTargetId", namespaces=ns) == "10002953957"
        assert transport.findtext("cmv:SNILS", namespaces=ns) == "00000000000"
        assert (
            transport.findtext(
                "cmv:ExternalRegistrationData/cmv:ExternalRegistrationNumber", namespaces=ns
            )
            == "42"
        )
        req_name = transport.findtext("cmv:ApplicationFileName", namespaces=ns)
        assert req_name == f"req_{request_id}.xml"
        assert archive.read(req_name) == b"<mock-request/>"


def test_pension_delivery_validates_transport_fields():
    with pytest.raises(ValidationError, match="snils"):
        PensionDeliveryTransport("123", "36401383000", "45344000", date(2026, 12, 3))
