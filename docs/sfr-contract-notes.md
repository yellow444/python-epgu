# ЗИРД 60013502. Расхождения в транспортном XML

Проверка воспроизводится локально. Для неё достаточно синтетических данных,
Go-клиента и схем из указанного ниже коммита.

## Код ФРГУ для доставки пенсии

На коммите `9829c3514b3c2da78ee53286c775e1273220ed2e` генератор
`NewService(...).Archive(...)` кладёт в транспортный XML
`FRGUTargetId=10002953957`, который также указан в спецификации доставки пенсии
для `10000000109`.
Для `60013502` таблица 4.2 спецификации ЗИРД v1.0 и транспортный пример
в репозитории указывают `364359127`.
[Константа Go](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/service.go#L13-L18) ·
[Транспортный пример](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/doc/trans-example.xml#L9) ·
[Спецификация ЗИРД v1.0](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/doc/Specifikaciya_API_EPGU_Prilozhenie_60013502_Dostavka_pensii_v1.0.docx)

В версии SDK 0.6.0 использовалось значение `364359127` из таблицы ЗИРД. Мы
ошибочно сочли `10002953957` дефектом Go-клиента. Код `364359127` также указан
в официальной спецификации назначения пенсии `60019724`. По сообщению
ofstudio, заявление ЗИРД с `10002953957` дошло до конечного успешного статуса
на тестовом пользователе ведомства. В версии 0.6.1 SDK использует
`10002953957`. Официальное уточнение для ЗИРД ожидается.
[Спецификация назначения пенсии](https://gu-st.ru/content/partners/api_for_gu/Specifikaciya_API_EPGU_Prilozhenie_60019724_Naznachenie_pensii_v1.3.docx) ·
[Результат проверки ofstudio на TEST](https://github.com/ofstudio/go-api-epgu/issues/2#issuecomment-7432608849)

XSD описывает `FRGUTargetId` как строку до 20 символов. При подстановке
каждого из двух значений в один и тот же XML схема его принимает.
Поэтому SDK явно проверяет код в тесте формирования архива.
[Тип поля в XSD](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/xsd/zird-types-1.0.2.xsd#L90-L96) ·
[Тест SDK](../tests/test_sfr_pension.py)

Сокращённый вывод из ZIP, сгенерированного Go-клиентом для `60013502`:

```xml
<FRGUTargetId>10002953957</FRGUTargetId>
```

Для воспроизведения запустите этот файл командой `go run /путь/к/repro.go`
из каталога Go-репозитория на указанном коммите. Программа печатает только
идентификатор ФРГУ из транспортного XML и не обращается к API Госуслуг.

```go
package main

import (
    "archive/zip"
    "bytes"
    "encoding/xml"
    "fmt"
    "strings"

    "github.com/ofstudio/go-api-epgu/services/sfr"
    zird "github.com/ofstudio/go-api-epgu/services/sfr/zird-60013502"
)

func main() {
    input := zird.ZIRD{
        Applicant: zird.Applicant{SNILS: sfr.MustParseSNILS("00000000000")},
    }
    service, err := zird.NewService("36401383000", input)
    if err != nil {
        panic(err)
    }
    archive, err := service.Archive(42)
    if err != nil {
        panic(err)
    }
    files, err := zip.NewReader(bytes.NewReader(archive.Data), int64(len(archive.Data)))
    if err != nil {
        panic(err)
    }
    for _, file := range files.File {
        if !strings.HasPrefix(file.Name, "trans_") {
            continue
        }
        reader, err := file.Open()
        if err != nil {
            panic(err)
        }
        defer reader.Close()
        var result struct {
            Target string `xml:"FRGUTargetId"`
        }
        if err := xml.NewDecoder(reader).Decode(&result); err != nil {
            panic(err)
        }
        fmt.Println(result.Target)
        return
    }
    panic("transport XML missing")
}
```

## Пример XML из спецификации расходится с XSD 1.0.2

В примере DOCX v1.0 используются пространства имён транспорта `1.0.0`,
поле `RegNum` и значение `FRGUTargetId=323684651`. Таблица 4.2 того же
документа указывает `364359127`. В транспортной XSD корневой элемент
`Request` принадлежит пространству имён `1.0.2`, а тип запроса требует
`SNILS` из 11 цифр.
[DOCX v1.0](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/doc/Specifikaciya_API_EPGU_Prilozhenie_60013502_Dostavka_pensii_v1.0.docx) ·
[Корневая XSD](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/xsd/zird-1.0.2.xsd) ·
[Тип запроса](https://github.com/ofstudio/go-api-epgu/blob/9829c3514b3c2da78ee53286c775e1273220ed2e/services/sfr/zird-60013502/xsd/zird-types-1.0.2.xsd#L62-L102)

Так выглядит полный транспортный пример с синтетическими реквизитами,
который проходит XSD 1.0.2:

```xml
<z:Request xmlns:z="urn://iis.ecp.ru/zird/1.0.2"
           xmlns:t="urn://iis.ecp.ru/zird/types/1.0.2"
           AF="ЗИРД_2025-05-01">
  <t:SNILS>00000000000</t:SNILS>
  <t:ExternalRegistrationData>
    <t:ExternalRegistrationNumber>42</t:ExternalRegistrationNumber>
    <t:ExternalRegistrationDate>2026-12-03</t:ExternalRegistrationDate>
  </t:ExternalRegistrationData>
  <t:FRGUTargetId>10002953957</t:FRGUTargetId>
  <t:ApplicationFileName>req_12345678-0000-4000-8000-012345678901.xml</t:ApplicationFileName>
</z:Request>
```

Две независимо проверенные замены в этом примере приводят к отказу
валидатора. Первая меняет оба URI с `1.0.2` на `1.0.0`. Вторая заменяет
`t:SNILS` на `t:RegNum`, оставляя остальной документ прежним.

Проверка вариантов `1.0.0` и `RegNum` выполнена локально по XSD. Прогон с
успешным статусом в TEST относится к коду ФРГУ, как описано выше.
