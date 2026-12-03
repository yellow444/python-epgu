# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2025 yellow444 <yellow444@gmail.com>
"""Локальная и безопасная проверка XML заявления по XSD услуги."""

from __future__ import annotations

from typing import Any, Mapping, Union
from urllib.parse import quote, unquote

from .errors import ConfigError, ValidationError

XmlContent = Union[str, bytes, bytearray]
_SCHEMA_BASE_URL = "https://epgu-xsd.invalid/"
_SCHEMA_NS = "{http://www.w3.org/2001/XMLSchema}"


def _as_xml_bytes(content: XmlContent, name: str) -> bytes:
    if isinstance(content, str):
        return content.encode("utf-8")
    if isinstance(content, (bytes, bytearray)):
        return bytes(content)
    raise TypeError(f"{name} должен быть str или bytes")


def _lxml_etree() -> Any:
    try:
        from lxml import etree  # type: ignore[import-untyped]
    except ImportError as exc:  # pragma: no cover - проверяется без extra вручную
        raise ConfigError(
            "Для XSD-валидации установите пакет с extra: pip install 'epgu-api[xml]'"
        ) from exc
    return etree


def _new_parser(etree: Any, *, allow_namespace_iris: bool) -> Any:
    return etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        huge_tree=False,
        recover=allow_namespace_iris,
    )


def _parse(etree: Any, parser: Any, source: bytes, *, base_url: str | None = None) -> Any:
    document = etree.fromstring(source, parser, base_url=base_url)
    for error in parser.error_log.filter_from_errors():
        # Старые форматы СФР используют кириллицу прямо в идентификаторах namespace.
        if error.type_name != "WAR_NS_URI" or error.message.isascii():
            raise ValidationError(error.message)
    return document


def _schema_url(path: str) -> str:
    if (
        not isinstance(path, str)
        or any(part in {"", ".", ".."} for part in path.split("/"))
        or any(char in path for char in "\\:#?%")
    ):
        raise ValueError(f"Ожидался относительный путь XSD внутри комплекта: {path!r}")
    return _SCHEMA_BASE_URL + quote(path, safe="/")


def validate_xml(xml_content: XmlContent, xsd_content: XmlContent) -> None:
    """Проверить XML по одной XSD. Зависимость `lxml` ставится через extra `xml`."""
    validate_xml_bundle(
        xml_content,
        entrypoint="schema.xsd",
        schemas={"schema.xsd": xsd_content},
    )


def validate_xml_bundle(
    xml_content: XmlContent,
    *,
    entrypoint: str,
    schemas: Mapping[str, XmlContent],
    allow_namespace_iris: bool = False,
) -> None:
    """Проверить XML по комплекту XSD, разрешая импорты только из `schemas`.

    Имена ключей представляют собой относительные пути с разделителем `/`.
    `entrypoint` указывает на корневую XSD в этом наборе. DTD, сеть и чтение
    файлов по указаниям из XML или XSD запрещены.
    `allow_namespace_iris` разрешает кириллические IRI в старых форматах СФР.
    """
    etree = _lxml_etree()
    root_url = _schema_url(entrypoint)
    if entrypoint not in schemas:
        raise ValidationError(f"В комплекте нет корневой XSD: {entrypoint}")
    parser = _new_parser(etree, allow_namespace_iris=allow_namespace_iris)
    sources: dict[str, bytes] = {}
    for path, content in schemas.items():
        url = _schema_url(path)
        source = _as_xml_bytes(content, path)
        try:
            parsed = _parse(etree, parser, source)
        except (ValidationError, etree.XMLSyntaxError) as exc:
            raise ValidationError(f"Некорректная XSD {path}: {exc}") from exc
        if parsed.getroottree().docinfo.doctype:
            raise ValidationError(f"Некорректная XSD {path}: DTD запрещён")
        # libxml2 ожидает URI в schemaLocation, в том числе для файлов с кириллицей.
        for directive in ("import", "include", "redefine"):
            for element in parsed.findall(_SCHEMA_NS + directive):
                location = element.get("schemaLocation")
                if location:
                    element.set("schemaLocation", quote(location, safe="/:%?&=+#@"))
        sources[unquote(url)] = etree.tostring(parsed, encoding="utf-8")

    class BundleResolver(etree.Resolver):  # type: ignore[name-defined]
        def resolve(self, url: str, public_id: str | None, context: Any) -> Any:
            source = sources.get(unquote(url))
            if source is None:
                # Возврат None позволил бы libxml2 искать XSD вне комплекта.
                raise OSError("Запрошенная XSD отсутствует в комплекте")
            return self.resolve_string(source, context, base_url=url)

    schema_parser = _new_parser(etree, allow_namespace_iris=allow_namespace_iris)
    schema_parser.resolvers.add(BundleResolver())
    try:
        schema_document = _parse(
            etree, schema_parser, sources[unquote(root_url)], base_url=root_url
        )
        schema = etree.XMLSchema(schema_document)
    except (OSError, ValidationError, etree.XMLSyntaxError, etree.XMLSchemaParseError) as exc:
        raise ValidationError(f"Некорректная XSD-схема: {exc}") from exc
    _validate_document(etree, parser, xml_content, schema)


def _validate_document(etree: Any, parser: Any, xml_content: XmlContent, schema: Any) -> None:
    try:
        document = _parse(etree, parser, _as_xml_bytes(xml_content, "xml_content"))
    except (ValidationError, etree.XMLSyntaxError) as exc:
        raise ValidationError(f"Некорректный XML: {exc}") from exc
    if document.getroottree().docinfo.doctype:
        raise ValidationError("Некорректный XML: DTD запрещён")

    try:
        if schema.validate(document):
            return
    except etree.XMLSchemaValidateError as exc:
        raise ValidationError(f"Ошибка XSD-валидации: {exc}") from exc
    messages = [str(error) for error in schema.error_log[:5]]
    detail = "; ".join(messages) or "документ не соответствует схеме"
    raise ValidationError(f"XML не соответствует XSD: {detail}")
