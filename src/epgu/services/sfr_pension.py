# SPDX-License-Identifier: Apache-2.0
"""Бизнес-XML СФР для личной подачи с доставкой пенсии через российский банк."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import IntEnum
from uuid import UUID
from xml.etree import ElementTree as ET

from ..archive import OrderArchive
from ..errors import ValidationError
from .sfr import PensionDeliveryTransport, _add, build_pension_delivery_archive, build_zird_archive

_ZDP = "http://пф.рф/ВЗЛ/ЗДП/2016-04-15"
_UT2014 = "http://пф.рф/унифицированныеТипы/2014-01-01"
_VZL2014 = "http://пф.рф/ВЗЛ/типы/2014-01-01"
_AF = "http://пф.рф/АФ"
_ZIRD = "http://пф.рф/ЗИРД/2025-05-01"
_UT2025 = "http://пф.рф/УТ/2025-01-01"
_VZL2025 = "http://пф.рф/ВЗЛ/типы/2025-01-01"
_MOSCOW = timezone(timedelta(hours=3))


def _digits(value: str, length: int, field: str) -> None:
    if not isinstance(value, str) or re.fullmatch(rf"[0-9]{{{length}}}", value) is None:
        raise ValidationError(f"{field}: ожидается {length} цифр")


def _text(value: str, limit: int, field: str, *, optional: bool = False) -> None:
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ValidationError(f"{field}: недопустимая длина")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValidationError(f"{field}: символы, недопустимые в XML")


def _date(value: date, field: str) -> None:
    if type(value) is not date:
        raise ValidationError(f"{field}: ожидается дата")


def _flag(value: bool) -> str:
    if type(value) is not bool:
        raise ValidationError("Признак СФР должен иметь тип bool")
    return "1" if value else "0"


class AddressType(IntEnum):
    RESIDENCE = 1
    STAY = 2
    ACTUAL = 3


@dataclass(frozen=True)
class RussianAddress:
    postal_code: str
    region: str
    address_type: AddressType
    city: str = ""
    settlement: str = ""
    district: str = ""
    street: str = ""
    house: str = ""
    apartment: str = ""

    def __post_init__(self) -> None:
        _digits(self.postal_code, 6, "Почтовый индекс")
        _text(self.region, 150, "Название региона")
        if not isinstance(self.address_type, AddressType):
            raise ValidationError("Неизвестный тип адреса СФР")
        if not (self.city.strip() or self.settlement.strip()):
            raise ValidationError("Укажите город или населённый пункт")
        for value in (self.city, self.settlement, self.district, self.street):
            _text(value, 150, "Часть адреса", optional=True)
        for value in (self.house, self.apartment):
            _text(value, 50, "Номер дома или квартиры", optional=True)


@dataclass(frozen=True)
class RussianPassport:
    series: str
    number: str
    issued_on: date
    issued_by: str
    issuer_code: str = ""

    def __post_init__(self) -> None:
        _digits(self.series, 4, "Серия паспорта")
        _digits(self.number, 6, "Номер паспорта")
        _date(self.issued_on, "Дата выдачи паспорта")
        _text(self.issued_by, 255, "Кем выдан паспорт")
        if self.issuer_code and not re.fullmatch(r"[0-9]{3}-?[0-9]{3}", self.issuer_code):
            raise ValidationError("Код подразделения должен содержать 6 цифр")


@dataclass(frozen=True)
class PensionApplicant:
    surname: str
    given_name: str
    birth_date: date
    snils: str
    passport: RussianPassport
    patronymic: str = ""
    phone: str = ""

    def __post_init__(self) -> None:
        _text(self.surname, 60, "Фамилия")
        _text(self.given_name, 60, "Имя")
        _text(self.patronymic, 60, "Отчество", optional=True)
        _date(self.birth_date, "Дата рождения")
        _digits(self.snils, 11, "СНИЛС")
        if self.phone and not re.fullmatch(r"8[0-9]{10}", self.phone):
            raise ValidationError("Телефон должен иметь вид 8XXXXXXXXXX")


@dataclass(frozen=True)
class BankAccount:
    bank_name: str
    number: str

    def __post_init__(self) -> None:
        _text(self.bank_name, 1024, "Наименование банка")
        _digits(self.number, 20, "Номер банковского счёта")


@dataclass(frozen=True)
class PensionDeliveryApplication:
    applicant: PensionApplicant
    office_name: str
    address: RussianAddress
    bank: BankAccount
    sex: str
    acknowledged: bool
    birth_place: str = ""
    birth_country: str = ""
    email: str = ""
    delivery_from: date | None = None

    def __post_init__(self) -> None:
        _text(self.office_name, 1024, "Наименование отделения СФР")
        if self.sex not in {"М", "Ж"}:
            raise ValidationError("Пол заявителя в ЗДП задаётся буквами М или Ж")
        _flag(self.acknowledged)
        _text(self.birth_place, 150, "Место рождения", optional=True)
        _text(self.birth_country, 150, "Страна рождения", optional=True)
        _text(self.email, 100, "Электронная почта", optional=True)
        if self.email and (len(self.email) < 7 or not re.fullmatch(r"[^\s@]+@[^\s@]+", self.email)):
            raise ValidationError("Некорректный адрес электронной почты ЗДП")
        if self.delivery_from is not None:
            _date(self.delivery_from, "Дата начала доставки")
            if self.delivery_from.day != 1:
                raise ValidationError("Дата начала доставки должна быть первым числом месяца")
        if self.address.house and not re.fullmatch(
            r"[0-9][0-9А-Яа-яЁё/-]{0,4}", self.address.house
        ):
            raise ValidationError("Номер дома ЗДП должен начинаться с цифры и иметь до 5 символов")


@dataclass(frozen=True)
class ZirdApplication:
    applicant: PensionApplicant
    office_code: str
    office_name: str
    addresses: tuple[RussianAddress, ...]
    bank: BankAccount
    bic: str
    passport_code: str
    filled_on: date
    keep_previous_delivery: bool = False
    request_payment_file: bool = False
    delivery_address: RussianAddress | None = None

    def __post_init__(self) -> None:
        _digits(self.office_code, 3, "Код территориального органа СФР")
        _text(self.office_name, 1024, "Наименование отделения СФР")
        _digits(self.bic, 9, "БИК")
        _text(self.passport_code, 20, "Код документа по справочнику СФР")
        _date(self.filled_on, "Дата заполнения")
        if not 1 <= len(self.addresses) <= 3:
            raise ValidationError("ЗИРД требует от одного до трёх адресов")
        if len({address.address_type for address in self.addresses}) != len(self.addresses):
            raise ValidationError("Типы адресов ЗИРД должны быть уникальны")
        _flag(self.keep_previous_delivery)
        _flag(self.request_payment_file)


def _identity(parent: ET.Element, ns: str, person: PensionApplicant) -> None:
    fio = _add(parent, ns, "ФИО")
    _add(fio, ns, "Фамилия", person.surname)
    _add(fio, ns, "Имя", person.given_name)
    if person.patronymic:
        _add(fio, ns, "Отчество", person.patronymic)


def _snils(value: str) -> str:
    return f"{value[:3]}-{value[3:6]}-{value[6:9]} {value[9:]}"


def _passport_fields(
    parent: ET.Element, ns: str, passport: RussianPassport, *, issuer_code: str
) -> None:
    _add(parent, ns, "Серия", passport.series)
    _add(parent, ns, "Номер", passport.number)
    _add(parent, ns, "ДатаВыдачи", passport.issued_on.isoformat())
    _add(parent, ns, "КемВыдан", passport.issued_by)
    if issuer_code:
        _add(parent, ns, "КодПодразделения", issuer_code)


def _address(
    parent: ET.Element, address: RussianAddress, *, legacy: bool, include_type: bool = True
) -> None:
    ns = _UT2014 if legacy else _UT2025
    if not legacy and include_type:
        _add(parent, ns, "ТипАдреса", str(int(address.address_type)))
    _add(parent, ns, "Индекс", address.postal_code)
    details = _add(parent, ns, "РоссийскийАдрес") if legacy else parent
    for tag, value in (
        ("Регион", address.region),
        ("Район", address.district),
        ("Город", address.city),
        ("НаселенныйПункт", address.settlement),
        ("Улица", address.street),
    ):
        if value:
            _add(_add(details, ns, tag), ns, "Название", value)
    for tag, value in (("Дом", address.house), ("Квартира", address.apartment)):
        if value:
            if legacy:
                _add(_add(details, ns, tag), ns, "Номер", value)
            else:
                _add(details, ns, tag, value)


def build_pension_delivery_xml(
    application: PensionDeliveryApplication,
    *,
    order_id: int,
    request_id: UUID,
    prepared_at: datetime,
) -> bytes:
    """Сформировать req-XML ЗДП для личной подачи через банк."""
    if type(order_id) is not int or not 0 < order_id < 10**50:
        raise ValidationError("Номер заявления ЗДП должен содержать от 1 до 50 цифр")
    if not isinstance(request_id, UUID):
        raise ValidationError("Идентификатор заявления ЗДП должен быть UUID")
    if not isinstance(prepared_at, datetime) or prepared_at.utcoffset() is None:
        raise ValidationError("Время формирования ЗДП должно содержать часовой пояс")
    prepared = prepared_at.astimezone(_MOSCOW)
    submitted_date = prepared.date().isoformat()
    person = application.applicant
    root = ET.Element(f"{{{_ZDP}}}ЭДПФР")
    request = _add(root, _ZDP, "ЗДП")
    _add(request, _VZL2014, "ТерОрган", application.office_name)
    _add(request, _VZL2014, "ДатаЗаполнения", submitted_date)
    applicant = _add(request, _ZDP, "Анкета")
    _identity(applicant, _UT2014, person)
    _add(applicant, _UT2014, "Пол", application.sex)
    _add(applicant, _UT2014, "ДатаРождения", person.birth_date.isoformat())
    _add(applicant, _UT2014, "СтраховойНомер", _snils(person.snils))
    birth = _add(applicant, _UT2014, "МестоРождения")
    _add(birth, _UT2014, "ТипМестаРождения", "ОСОБОЕ")
    if application.birth_place:
        _add(birth, _UT2014, "ГородРождения", application.birth_place)
    if application.birth_country:
        _add(birth, _UT2014, "СтранаРождения", application.birth_country)
    _add(_add(applicant, _UT2014, "Гражданство"), _UT2014, "Тип", "1")
    address_tag = {
        AddressType.RESIDENCE: "АдресРегистрации",
        AddressType.STAY: "АдресПребывания",
        AddressType.ACTUAL: "АдресФактический",
    }[application.address.address_type]
    _address(_add(applicant, _UT2014, address_tag), application.address, legacy=True)
    if person.phone:
        _add(_add(applicant, _UT2014, "Телефоны"), _UT2014, "Телефон", person.phone)
    if application.email:
        _add(applicant, _UT2014, "АдресЭлПочты", application.email)
    passport = _add(applicant, _UT2014, "УдостоверяющийДокументОграниченногоСрока")
    _add(passport, _UT2014, "ТипДокумента", "ПАСПОРТ РОССИИ")
    _passport_fields(
        passport, _UT2014, person.passport, issuer_code=person.passport.issuer_code.replace("-", "")
    )
    delivery = _add(request, _ZDP, "СведенияОДоставке")
    if application.delivery_from is not None:
        _add(delivery, _ZDP, "ДатаДоставки", application.delivery_from.isoformat())
    _add(delivery, _ZDP, "МестоДоставки", str(int(application.address.address_type)))
    _add(delivery, _ZDP, "Получатель", "1")
    _add(delivery, _ZDP, "СпособДоставки", "2")
    _add(delivery, _ZDP, "НаименованиеОрганизации", application.bank.bank_name)
    _address(_add(delivery, _ZDP, "Адрес"), application.address, legacy=True)
    _add(delivery, _ZDP, "НомерСчета", application.bank.number)
    _add(request, _ZDP, "ПризнакОзнакомления", _flag(application.acknowledged))
    system = _add(root, _ZDP, "СлужебнаяИнформация")
    _add(system, _AF, "GUID", str(request_id))
    _add(system, _AF, "ДатаВремя", prepared.replace(tzinfo=None).isoformat(timespec="seconds"))
    _add(system, _ZDP, "НомерВнешний", str(order_id))
    _add(system, _ZDP, "ДатаПодачи", submitted_date)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def build_zird_xml(application: ZirdApplication) -> bytes:
    """Сформировать req-XML ЗИРД для личной подачи через российский банк."""
    person = application.applicant
    root = ET.Element(f"{{{_ZIRD}}}ЭДСФР")
    request = _add(root, _ZIRD, "ЗИРД")
    office = _add(request, _ZIRD, "ТОСФР")
    _add(office, _UT2025, "Код", application.office_code)
    _add(office, _UT2025, "Наименование", application.office_name)
    applicant = _add(request, _ZIRD, "Заявитель")
    _identity(applicant, _UT2025, person)
    _add(applicant, _UT2025, "СНИЛС", _snils(person.snils))
    _add(applicant, _UT2025, "ДатаРождения", person.birth_date.isoformat())
    for address in application.addresses:
        _address(_add(applicant, _ZIRD, "Адрес"), address, legacy=False)
    if application.delivery_address is not None:
        _address(
            _add(applicant, _ZIRD, "АдресДоставки"),
            application.delivery_address,
            legacy=False,
            include_type=False,
        )
    passport = _add(applicant, _UT2025, "УдостоверяющийДокумент")
    _add(passport, _UT2025, "Код", application.passport_code)
    _add(passport, _UT2025, "Наименование", "Паспорт гражданина РФ")
    _passport_fields(passport, _UT2025, person.passport, issuer_code=person.passport.issuer_code)
    if person.phone:
        _add(applicant, _UT2025, "Телефон", person.phone)
    delivery = _add(request, _ZIRD, "Доставка")
    _add(delivery, _ZIRD, "Получатель", "1")
    pension = _add(delivery, _ZIRD, "ЗДП")
    _add(pension, _ZIRD, "ЗапросВыплатногоДела", _flag(application.request_payment_file))
    bank = _add(pension, _ZIRD, "Банк")
    _add(bank, _VZL2025, "НаименованиеОрганизации", application.bank.bank_name)
    _add(bank, _VZL2025, "БИК", application.bic)
    _add(bank, _VZL2025, "НомерСчета", application.bank.number)
    _add(bank, _VZL2025, "УчестьПрежнююДоставку", _flag(application.keep_previous_delivery))
    _add(request, _ZIRD, "ДатаЗаполнения", application.filled_on.isoformat())
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def build_pension_bank_archive(
    application: PensionDeliveryApplication,
    *,
    okato: str,
    oktmo: str,
    order_id: int,
    request_id: UUID,
    prepared_at: datetime,
) -> OrderArchive:
    """Собрать оба файла ЗДП с общими СНИЛС, датой, UUID и номером заявки."""
    request = build_pension_delivery_xml(
        application, order_id=order_id, request_id=request_id, prepared_at=prepared_at
    )
    transport = PensionDeliveryTransport(
        application.applicant.snils, okato, oktmo, prepared_at.astimezone(_MOSCOW).date()
    )
    return build_pension_delivery_archive(
        transport, request, order_id=order_id, request_id=request_id
    )


def build_zird_bank_archive(
    application: ZirdApplication,
    *,
    order_id: int,
    request_id: UUID,
    registered_on: date,
) -> OrderArchive:
    """Собрать оба файла ЗИРД и перенести СНИЛС заявителя в транспорт."""
    return build_zird_archive(
        build_zird_xml(application),
        snils=application.applicant.snils,
        registered_on=registered_on,
        order_id=order_id,
        request_id=request_id,
    )
