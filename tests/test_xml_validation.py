# SPDX-License-Identifier: Apache-2.0
import pytest

from epgu import validate_xml, validate_xml_bundle
from epgu.errors import ValidationError

XSD = b"""\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:element name="request">
    <xs:complexType>
      <xs:sequence>
        <xs:element name="orderId" type="xs:positiveInteger"/>
      </xs:sequence>
    </xs:complexType>
  </xs:element>
</xs:schema>
"""


def test_validate_xml_accepts_document_matching_schema():
    validate_xml(b"<request><orderId>42</orderId></request>", XSD)


def test_validate_xml_rejects_schema_mismatch():
    with pytest.raises(ValidationError, match="не соответствует"):
        validate_xml(b"<request><orderId>zero</orderId></request>", XSD)


def test_validate_xml_rejects_malformed_document_and_schema():
    with pytest.raises(ValidationError, match="Некорректный XML"):
        validate_xml(b"<request>", XSD)
    with pytest.raises(ValidationError, match="XSD"):
        validate_xml(b"<request/>", b"<schema>")


def test_validate_xml_does_not_resolve_external_entities(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET", encoding="utf-8")
    payload = f"""\
<!DOCTYPE request [<!ENTITY xxe SYSTEM "{secret.as_uri()}">]>
<request><orderId>&xxe;</orderId></request>
"""
    with pytest.raises(ValidationError):
        validate_xml(payload, XSD)


ROOT_SCHEMA = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:sfr="urn:example:sfr">
    <xs:import namespace="urn:example:sfr" schemaLocation="../sfr/types.xsd"/>
    <xs:element name="request" type="sfr:OrderNumber"/>
</xs:schema>
"""
TYPES_SCHEMA = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="urn:example:sfr">
    <xs:include schemaLocation="числа.xsd"/>
</xs:schema>
"""
NUMBERS_SCHEMA = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
    <xs:simpleType name="OrderNumber">
        <xs:restriction base="xs:positiveInteger"/>
    </xs:simpleType>
</xs:schema>
"""
ENTRYPOINT = "service/request.xsd"


def test_validate_xml_bundle_loads_recursive_relative_import_and_include():
    schemas = {
        ENTRYPOINT: ROOT_SCHEMA,
        "sfr/types.xsd": TYPES_SCHEMA,
        "sfr/числа.xsd": NUMBERS_SCHEMA,
    }

    validate_xml_bundle("<request>42</request>", entrypoint=ENTRYPOINT, schemas=schemas)
    with pytest.raises(ValidationError, match="не соответствует"):
        validate_xml_bundle("<request>0</request>", entrypoint=ENTRYPOINT, schemas=schemas)


def test_validate_xml_bundle_reports_missing_entrypoint():
    with pytest.raises(ValidationError, match="нет корневой XSD"):
        validate_xml_bundle("<request/>", entrypoint=ENTRYPOINT, schemas={})


def test_validate_xml_bundle_rejects_missing_import():
    with pytest.raises(ValidationError, match="XSD"):
        validate_xml_bundle(
            "<request>42</request>",
            entrypoint=ENTRYPOINT,
            schemas={
                ENTRYPOINT: ROOT_SCHEMA,
            },
        )


def test_validate_xml_bundle_does_not_load_files_from_disk(tmp_path):
    child = tmp_path / "numbers.xsd"
    child.write_text(NUMBERS_SCHEMA, encoding="utf-8")
    root = f"""\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
    <xs:include schemaLocation="{child.as_uri()}"/>
    <xs:element name="request" type="OrderNumber"/>
</xs:schema>
"""
    with pytest.raises(ValidationError, match="XSD"):
        validate_xml("<request>42</request>", root)


def test_validate_xml_bundle_rejects_dtd_in_dependency():
    with pytest.raises(ValidationError, match="DTD запрещён"):
        validate_xml_bundle(
            "<request>42</request>",
            entrypoint=ENTRYPOINT,
            schemas={
                ENTRYPOINT: ROOT_SCHEMA,
                "sfr/types.xsd": "<!DOCTYPE xs:schema>" + TYPES_SCHEMA,
            },
        )


def test_sfr_namespace_iri_is_opt_in_and_other_xml_errors_still_fail():
    schema = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:p="http://пф.рф/тест" targetNamespace="http://пф.рф/тест">
    <xs:element name="request" type="xs:positiveInteger"/>
</xs:schema>
"""
    data = '<p:request xmlns:p="http://пф.рф/тест">42</p:request>'
    inputs = {"entrypoint": "root.xsd", "schemas": {"root.xsd": schema}}
    with pytest.raises(ValidationError, match="XSD"):
        validate_xml_bundle(data, **inputs)
    validate_xml_bundle(data, **inputs, allow_namespace_iris=True)
    with pytest.raises(ValidationError, match="Некорректный XML"):
        validate_xml_bundle(
            data.replace("</p:request>", "</p:wrong>"), **inputs, allow_namespace_iris=True
        )
    with pytest.raises(ValidationError, match="DTD запрещён"):
        validate_xml_bundle("<!DOCTYPE request>" + data, **inputs, allow_namespace_iris=True)
