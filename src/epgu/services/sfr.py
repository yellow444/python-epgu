# SPDX-License-Identifier: Apache-2.0
"""Транспортные комплекты СФР для услуг 10000000109 и 60013502."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from uuid import UUID
from xml.etree import ElementTree as ET

from ..archive import OrderArchive
from ..errors import ValidationError
from ..models import OrderMeta

PENSION_DELIVERY_CODE = "10000000109"
ZIRD_CODE = "60013502"
_REQUEST_NS = "urn://cmv.pfr.ru/zdp/1.0.1"
_TYPES_NS = "urn://cmv.pfr.ru/types/1.0.1"
_FRGU_TARGET_CODE = "10002953957"
_ZIRD_NS = "urn://iis.ecp.ru/zird/1.0.2"
_ZIRD_TYPES_NS = "urn://iis.ecp.ru/zird/types/1.0.2"
_ZIRD_FRGU_TARGET_CODE = "10002953957"


@dataclass(frozen=True)
class PensionDeliveryTransport:
    """Реквизиты транспортного XML по приложению к спецификации ЕПГУ v1.1."""

    snils: str
    okato: str
    oktmo: str
    registered_on: date
    mfc_code: str = ""

    def __post_init__(self) -> None:
        for field, pattern in (
            ("snils", r"[0-9]{11}"),
            ("okato", r"[0-9]{8,11}"),
            ("oktmo", r"[0-9]{8,11}"),
        ):
            if not re.fullmatch(pattern, getattr(self, field)):
                raise ValidationError(f"Недопустимый формат поля СФР: {field}")
        if type(self.registered_on) is not date:
            raise ValidationError("Дата регистрации СФР должна быть datetime.date")
        if len(self.mfc_code) > 20:
            raise ValidationError("Код МФЦ должен содержать не более 20 символов")


def pension_delivery_meta(region: str) -> OrderMeta:
    """Создать метаданные для резервирования номера услуги 10000000109."""
    return OrderMeta(region, PENSION_DELIVERY_CODE, f"-{PENSION_DELIVERY_CODE}")


def zird_meta(region: str) -> OrderMeta:
    """Создать метаданные для резервирования номера услуги 60013502."""
    return OrderMeta(region, ZIRD_CODE, f"-{ZIRD_CODE}")


def _request_file(request_xml: bytes, order_id: int, request_id: UUID) -> str:
    if type(order_id) is not int or not 0 < order_id < 10**50:
        raise ValidationError("Номер заявления СФР должен содержать от 1 до 50 цифр")
    if not isinstance(request_id, UUID):
        raise ValidationError("Идентификатор пары файлов СФР должен быть UUID")
    if not isinstance(request_xml, bytes) or not request_xml.strip():
        raise ValidationError("Для комплекта СФР нужен непустой бизнес-XML")
    return f"req_{request_id}.xml"


def _add(parent: ET.Element, namespace: str, tag: str, text: str | None = None) -> ET.Element:
    element = ET.SubElement(parent, f"{{{namespace}}}{tag}")
    element.text = text
    return element


def _registration(root: ET.Element, types_ns: str, order_id: int, registered_on: date) -> None:
    registration = _add(root, types_ns, "ExternalRegistrationData")
    _add(registration, types_ns, "ExternalRegistrationNumber", str(order_id))
    _add(registration, types_ns, "ExternalRegistrationDate", registered_on.isoformat())


def build_pension_delivery_archive(
    transport: PensionDeliveryTransport,
    request_xml: bytes,
    *,
    order_id: int,
    request_id: UUID,
) -> OrderArchive:
    """Собрать два XML для порционной отправки после резервирования номера.

    Бизнес-XML готовит вызывающий код по схеме выбранного сценария СФР.
    Транспортный XML строится из переданных данных и ссылается на тот же
    req-файл, который помещается в ZIP. Подпись по контракту не требуется.
    """
    request_name = _request_file(request_xml, order_id, request_id)
    root = ET.Element(f"{{{_REQUEST_NS}}}Request")
    _add(root, _TYPES_NS, "SNILS", transport.snils)
    _registration(root, _TYPES_NS, order_id, transport.registered_on)
    _add(root, _TYPES_NS, "OKATO", transport.okato)
    _add(root, _TYPES_NS, "OKTMO", transport.oktmo)
    _add(root, _TYPES_NS, "MFCCode", transport.mfc_code)
    _add(root, _TYPES_NS, "ApplicationFileName", request_name)
    _add(root, _REQUEST_NS, "FRGUTargetId", _FRGU_TARGET_CODE)
    return _archive(root, request_name, request_xml, request_id)


def build_zird_archive(
    request_xml: bytes,
    *,
    snils: str,
    registered_on: date,
    order_id: int,
    request_id: UUID,
    mfc_code: str = "",
) -> OrderArchive:
    """Собрать комплект ЗИРД 60013502. Транспорт сверяется с XSD 1.0.2."""
    request_name = _request_file(request_xml, order_id, request_id)
    if not re.fullmatch(r"[0-9]{11}", snils):
        raise ValidationError("СНИЛС для транспорта ЗИРД должен содержать 11 цифр")
    if type(registered_on) is not date:
        raise ValidationError("Дата регистрации ЗИРД должна быть datetime.date")
    if len(mfc_code) > 20:
        raise ValidationError("Код МФЦ должен содержать не более 20 символов")
    root = ET.Element(f"{{{_ZIRD_NS}}}Request", {"AF": "ЗИРД_2025-05-01"})
    _add(root, _ZIRD_TYPES_NS, "SNILS", snils)
    _registration(root, _ZIRD_TYPES_NS, order_id, registered_on)
    if mfc_code:
        _add(root, _ZIRD_TYPES_NS, "MFCCode", mfc_code)
    _add(root, _ZIRD_TYPES_NS, "FRGUTargetId", _ZIRD_FRGU_TARGET_CODE)
    _add(root, _ZIRD_TYPES_NS, "ApplicationFileName", request_name)
    return _archive(root, request_name, request_xml, request_id)


def _archive(
    root: ET.Element, request_name: str, request_xml: bytes, request_id: UUID
) -> OrderArchive:
    archive = OrderArchive()
    archive.add_file(
        f"trans_{request_id}.xml",
        ET.tostring(root, encoding="utf-8", xml_declaration=True),
    )
    archive.add_file(request_name, request_xml)
    return archive
