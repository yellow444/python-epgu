# epgu-api

Типизированный Python SDK для API Госуслуг и ЕСИА. Резервирует номер заявления,
отправляет архив, читает статусы и скачивает результат. Работает отдельно от
веб-интерфейса и шлюза проекта [EPGU](https://github.com/yellow444/epgu).

**Внедрение и поддержка** · [Telegram @magnMaks](https://t.me/magnMaks) · [yellow444@gmail.com](mailto:yellow444@gmail.com)

- **От 5 000 ₽** — консультация по КриптоПро/PyCades в Linux, CAdES, XSD или подготовке к TEST/PROD.
- **От 20 000 ₽** — развёртывание шлюза EPGU или Bell на вашем сервере.
- **От 35 000 ₽** — интеграция под ключ с ЕСИА, Госключом, услугами ЕПГУ, 1С или Битрикс24. Работаем и на субподряде.
- **По запросу** — отдельная коммерческая лицензия на веб-часть EPGU и Bell Multi для нескольких организаций. [Условия и порядок заказа](https://github.com/yellow444/python-epgu/blob/main/COMMERCIAL-LICENSE.md).

**Выберите инструмент.** Используйте `epgu-api` в своём Python-коде, [EPGU](https://github.com/yellow444/epgu) как REST-шлюз с веб-интерфейсом и реестром услуг или [EPGU Bell](https://github.com/yellow444/epgu-bell) для выгрузки уведомлений в 1С, Битрикс24 и другие системы.

## Полезно? Поставьте звезду на GitHub

[![Звёзды GitHub](https://img.shields.io/github/stars/yellow444/python-epgu?style=flat&logo=github&label=Stars)](https://github.com/yellow444/python-epgu#start-of-content)
[![Клонирования и просмотры за 7 дней](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fyellow444%2Fepgu%2Ftraffic-badges%2Fpython-epgu.json&cacheSeconds=3600)](https://github.com/yellow444/epgu/tree/traffic-badges)

**Веб-студиям и 1С-франчайзи** · [Обсудить внедрение на субподряде](https://t.me/magnMaks) · [Гайд по интеграции уведомлений Bell](https://github.com/yellow444/epgu-bell/blob/main/docs/INTEGRATIONS.md)

## Возможности

- `EpguClient`: резервирование номера, прямая или порционная загрузка, статусы,
  отмена заявления, НСИ и скачивание файлов по ссылкам `terrabyte://`.
- `push_v2` и `push_chunked_v2` по спецификации 1.15 сохраняют необязательное
  предупреждение ведомства из успешного ответа. Методы v1 остаются доступны.
- ЕСИА: организационный поток `ext-app` и пользовательский OAuth2 Authorization Code.
- `OrderArchive`: безопасная сборка ZIP с отсоединёнными `.sig`.
- `CryptoProSigner` через устанавливаемый отдельно `pycades` или
  `CallableSigner` для HSM/внешнего сервиса подписи.
- `validate_xml`: локальная XSD-валидация без DTD, внешних сущностей и сетевого
  доступа.
- Типизированные контракты ФССП и Госключа, чтение сообщений и файлов Госпочты.
- Python 3.10–3.14. Для базового клиента достаточно `httpx`.

## Установка

```console
python -m pip install epgu-api
```

Wheel и архив исходников также доступны в [релизах GitHub](https://github.com/yellow444/python-epgu/releases).

Для XSD-валидации:

```console
python -m pip install "epgu-api[xml]"
```

`pycades` поставляется с КриптоПро CSP и не публикуется в PyPI. Без него
используйте `CallableSigner` или заранее полученный access token.

## Проверка XML по комплекту XSD

Если основной файл XSD ссылается на другие схемы через `xs:import` или
`xs:include`, передайте весь комплект, сохраняя относительные пути.
Валидатор читает только переданные схемы и поддерживает имена файлов с кириллицей.

```python
from pathlib import Path

from epgu import validate_xml_bundle

schema_dir = Path("schemas")
schemas = {
    path.relative_to(schema_dir).as_posix(): path.read_bytes()
    for path in schema_dir.rglob("*.xsd")
}
validate_xml_bundle(
    Path("req.xml").read_bytes(),
    entrypoint="service/request.xsd",
    schemas=schemas,
)
```

Для одной автономной схемы подходит `validate_xml(xml, xsd)`.
Схемы СФР с кириллицей в URI пространств имён проверяются с
`allow_namespace_iris=True`.

## СФР: доставка пенсии (10000000109 и 60013502)

`epgu.services.sfr_pension` строит `req_{guid}.xml` и `trans_{guid}.xml`
для личной подачи с выплатой пенсии через российский банк по паспорту РФ.
Для подачи через представителя, Почту России и других вариантов можно
передать собственный бизнес-XML в `epgu.services.sfr`.

Обе услуги требуют подтверждённую учётную запись гражданина и допуск ИС.
Операция состоит из резервирования номера и порционной загрузки ZIP.

```python
from datetime import datetime, timezone
from uuid import uuid4

from epgu.services.sfr import pension_delivery_meta
from epgu.services.sfr_pension import build_pension_bank_archive

meta = pension_delivery_meta(okato)
order_id = client.create_order(meta)
archive = build_pension_bank_archive(
    application,  # PensionDeliveryApplication с данными, введёнными заявителем
    okato=okato,
    oktmo=oktmo,
    order_id=order_id,
    request_id=uuid4(),
    prepared_at=datetime.now(timezone.utc),
)
response = client.push_chunked(meta.to_payload(), archive.to_bytes(), order_id=order_id)
```

Для `60013502` используются `zird_meta`, `ZirdApplication` и
`build_zird_bank_archive`. В транспортном XML ЗИРД 1.0.2 передаются
`SNILS` и `FRGUTargetId=10002953957`. С этим кодом, по сообщению автора Go-клиента,
заявление дошло до успешного конечного статуса в TEST.
В HTTP по-прежнему передаётся `targetCode=-60013502`. Код территориального органа СФР в бизнес-XML
состоит из трёх цифр, а код документа берётся из справочника СФР.

Форматы сверены локально с XSD. HTTP-сценарии проверены на синтетических
ответах. Спецификации доступны в [каталоге API Госуслуг](https://partners.gosuslugi.ru/catalog/api_for_gu).

Минимальные примеры расхождений в `60013502` собраны в
[заметках о контракте СФР](https://github.com/yellow444/python-epgu/blob/v0.6.1/docs/sfr-contract-notes.md).

## Быстрый пример без доступа к Госуслугам

Скрипт [mock_roundtrip.py](https://github.com/yellow444/python-epgu/blob/main/examples/mock_roundtrip.py) проводит заявку через
резервирование номера, загрузку архива и чтение статуса. HTTP-ответы
синтетические, ключ и сертификат для прогона не нужны.

```console
python -X utf8 examples/mock_roundtrip.py
```

## Организация / информационная система

Секреты берутся из окружения; не храните API-Key, PIN и контейнер ключа в Git.

```python
import os

from epgu import EpguClient, OrderArchive, OrderMeta, TEST, validate_xml
from epgu.auth import OrgTokenProvider
from epgu.signature import CryptoProSigner

signer = CryptoProSigner(
    thumbprint=os.environ["EPGU_CERT_THUMBPRINT"],
    pin=os.environ.get("EPGU_KEY_PIN"),
)
auth = OrgTokenProvider(os.environ["EPGU_API_KEY"], signer, env=TEST)
meta = OrderMeta(
    region=os.environ["EPGU_REGION"],
    service_code=os.environ["EPGU_SERVICE_CODE"],
    target_code=os.environ["EPGU_TARGET_CODE"],
)

req_xml = open("req.xml", "rb").read()
req_xsd = open("req.xsd", "rb").read()
validate_xml(req_xml, req_xsd)

archive = OrderArchive(signer=signer)
archive.add_file("req.xml", req_xml)
archive.add_signed_file("piev_epgu.xml", open("piev_epgu.xml", "rb").read())

with EpguClient(auth, env=TEST) as client:
    order_id = client.create_order(meta)
    client.push_chunked(meta.to_payload(), archive.to_bytes(), order_id=order_id)
```

`push_chunked` делит архив по 5 000 000 байт. Для нескольких частей форма
содержит номера `chunk=0..n-1`, а файлы называются `piev_epgu.z001`,
`piev_epgu.z002` и так далее. Размер можно задать через `chunk_size`.

Одношаговый `push` самостоятельно создаёт заявление и возвращает JSON с
`orderId`; предварительный вызов `create_order` для него не нужен.

Чтобы получить предупреждение ведомства, используйте `push_v2` или
`push_chunked_v2`. Прямому вызову нужны метаданные и архив. При отправке
по частям метаданные передаются при резервировании номера, а в запрос
`push_chunked_v2` уходят номер и части архива.

```python
with EpguClient(auth, env=TEST) as client:
    order_id = client.create_order(meta)
    result = client.push_chunked_v2(archive.to_bytes(), order_id=order_id)
    if result.message:
        print(result.message)
```

`ServiceUnavailableError` означает, что ЕПГУ вернул прикладной код
`service_unavailable`. Успешный ответ с предупреждением всё равно содержит
номер заявления, по которому можно запросить статус.

## Госключ

Три контракта проходят опубликованные XSD: `10000000374/УНЭП`, `60025907`
(УКЭП юридического лица/ИП) и `60080470` (сертификат Федерального
казначейства). `10000000374/УКЭП` и `60079416` доступны в реестре capability,
но намеренно завершаются `UnsupportedGoskeyContractError`: в официальных
документах отсутствует нужная XSD либо противоречат имена и кратность полей.

```python
import os
from datetime import datetime, timedelta, timezone

from epgu.services import submit_goskey
from epgu.services.goskey import (
    GoskeyAttribute,
    IndividualRecipient,
    IndividualSignRequest,
    SigningVariant,
)

moscow = timezone(timedelta(hours=3))
deadline = datetime.now(moscow) + timedelta(hours=1)
request = IndividualSignRequest(
    variant=SigningVariant.UNEP,
    recipient=IndividualRecipient(snils=os.environ["EPGU_RECIPIENT_SNILS"]),
    sign_expiration=deadline,
    description="Документы на подпись",
    attributes=(
        GoskeyAttribute("orgName", "ООО Ромашка"),
        GoskeyAttribute("orgINN", os.environ["EPGU_ORG_INN"]),
    ),
)

# client - настроенный EpguClient, signer - реализация detached CAdES-подписи.
result = submit_goskey(
    client,
    region="36",
    request=request,
    documents={"document.pdf": pdf_bytes},
    signer=signer,
)
print(result.order_id, result.transport)
```

`submit_goskey` непосредственно перед отправкой проверяет временное окно
(будущее, Москва +03:00, не более 24 часов), переиспользует общий
`OrderArchive`, подписывает `req.xml` вместе с каждым бизнес-документом и сам
выбирает прямой `push` либо `order + push/chunked`. Низкоуровневые функции
`build_signed_archive`, `select_transport` и `validate_submission_window`
также остаются публичными. Структурный `ManifestReport`
проверяет пары файлов, имена, расширения и лимиты, но не выдаёт себя за
криптографическую проверку CAdES/цепочки сертификата.

## Гражданин / OAuth2 ЕСИА

Сохраните выданный `state` в серверной сессии и сравните его с callback. Метод
`exchange_callback` проверяет адрес возврата, единственность параметров,
OAuth-ошибку и одноразовость `state`.

```python
import os

from epgu import TEST
from epgu.auth import AasClient
from epgu.signature import CryptoProSigner

aas = AasClient(
    os.environ["ESIA_CLIENT_ID"],
    CryptoProSigner(
        thumbprint=os.environ["EPGU_CERT_THUMBPRINT"],
        pin=os.environ.get("EPGU_KEY_PIN"),
    ),
    env=TEST,
    redirect_uri="https://app.example/esia/callback",
)

authorization_url, state = aas.authorization_url()
# Сохраните state в серверной сессии, затем перенаправьте пользователя.

# В обработчике callback_url - полный URL текущего запроса, а expected_state
# загружен из серверной сессии, не из query-параметра.
token = aas.exchange_callback(callback_url, expected_state=expected_state)
```

Если callback обрабатывается тем же экземпляром `AasClient`, он умеет сверить
`state` со своим одноразовым in-memory хранилищем и без `expected_state`.
Многопроцессному приложению нужно внешнее серверное хранилище.

## Планы операций своего backend

`epgu.integration.IntegrationClient` ходит не в Госуслуги, а в backend
установки по ключу интеграции (`Authorization: Bearer`). Адрес backend
задаётся явно. `http://` допускается только с `allow_insecure_http=True` и
только для loopback (`localhost`, `127.0.0.0/8`, `[::1]`). Одобряет план
человек в интерфейсе установки: в клиенте такого метода нет.

Ответы проверяются по контракту. План с чужим `plan_id` или полями не того
вида даёт `UnexpectedResponse`. Ответ execute 200 считается успехом, только
если это `succeeded` того же плана; иначе исход неизвестен. Ключ
вырезается из всех полей ошибки.

`timeout` задаёт таймауты httpx на соединение, чтение, запись и пул. Таймаут
чтения действует на каждое ожидание данных, а не на весь ответ, поэтому
общего срока на запрос в Python-клиенте нет. Между раскодированными порциями
тела клиент дополнительно прерывает чтение, если прошло больше `timeout`, но
сжатое тело может долго не давать таких порций. Любой сбой у
`execute_plan` это `OutcomeUnknown` без повтора.

```python
from epgu.integration import IntegrationClient, OutcomeUnknown

with IntegrationClient("https://epgu.example/api", key) as api:
    plan = api.prepare_plan("svc.send", "target-1", payload,
                            idempotency_key="order-42-v1")
    # ... план одобрен человеком ...
    try:
        api.execute_plan(plan.plan_id, plan.plan_hash)
    except OutcomeUnknown as err:
        # Повтора нет. Списки None, если сервер их не прислал.
        print(err.completed_calls, err.uncertain_calls)
```

## Контракты ответов

```python
order = client.order_info(order_id)
print(order.order_id, order.status_code, order.status_history_id)

page = client.orders_status([order_id], page_num=0, page_size=50)
print(page.count, page.total_count, page[0].search_status)

result = client.dictionary("DICTIONARY_CODE", tree_filtering="ONELEVEL")
print(result.total, result[0].value)

attachment = order.file("result.xml")
if attachment is not None:
    body = client.download_file(
        attachment.link,
        status_history_id=order.status_history_id,
        eservice_code=meta.service_code,
    )
```

HTTP-ошибки доступны как `HttpError`, прикладные JSON-ошибки с `code` - как
`ApiError`. Ошибка НСИ в HTTP 200 также преобразуется в `ApiError`.

## Контуры

| Имя | ЕСИА | ЕПГУ |
| --- | --- | --- |
| `TEST` | `esia-portal1.test.gosuslugi.ru` | `svcdev-gostapi.test.gosuslugi.ru` |
| `PROD` | `esia.gosuslugi.ru` | `www.gosuslugi.ru` |
| `TEST_BETA` | `esia-portal1.test.gosuslugi.ru` | устаревающий `svcdev-beta.test.gosuslugi.ru` |

Свой контур задаётся через `Env(esia="https://...", epgu="https://...")`.

## Разработка и выпуск

```console
python -m pip install -e ".[dev]"
python -m pytest
python -X utf8 examples/mock_roundtrip.py
python -m build
python -m twine check dist/*
```

В [CI](https://github.com/yellow444/python-epgu/actions/workflows/ci.yml) тесты идут на Linux и Windows. Перед выпуском
обновите версию в `pyproject.toml`, `epgu.__version__` и `CHANGELOG.md`.
[Workflow публикации](https://github.com/yellow444/python-epgu/blob/main/.github/workflows/publish.yml) запускается вручную
с тега версии и использует PyPI Trusted Publishing.

## Лицензия

Начиная с epgu-api 0.4.0 действует Apache-2.0, полный текст находится в [LICENSE](https://github.com/yellow444/python-epgu/blob/main/LICENSE). Библиотеку можно встраивать в закрытые и коммерческие программы на условиях Apache без покупки отдельной лицензии. Сохраняйте применимые уведомления из [NOTICE](https://github.com/yellow444/python-epgu/blob/main/NOTICE).

[Коммерческое использование и сопровождение](https://github.com/yellow444/python-epgu/blob/main/COMMERCIAL-LICENSE.md) описаны отдельно. Условия старых версий, лицензии КриптоПро CSP/pycades и AGPL для backend/UI сохраняются. [Карта лицензий проекта](https://github.com/yellow444/epgu/blob/main/project/LICENSING.md).

## Технические границы

Для работы с ЕПГУ нужны допуск информационной системы к выбранной услуге и
учётные данные для соответствующего потока авторизации. Состав ZIP и схема XML
зависят от услуги. Условия подключения и контракты описаны в
[каталоге API Госуслуг](https://partners.gosuslugi.ru/catalog/api_for_gu).
Локальная XSD-проверка и синтетические HTTP-сценарии подтверждают работу клиента
на этих примерах. Приёмка в TEST или PROD проводится отдельно для конкретной ИС.
