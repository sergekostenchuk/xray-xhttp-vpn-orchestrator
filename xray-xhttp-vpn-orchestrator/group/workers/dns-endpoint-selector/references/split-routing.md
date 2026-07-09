# Split Routing

Rules must be ordered from specific direct/local rules to any explicit proxy rules. Do not emit an empty field catch-all: Xray rejects rules without effective match fields. Unmatched traffic uses the first outbound, which must therefore be the reviewed proxy outbound.

Check at least:

- `.ru`
- `.su`
- `.xn--p1ai`
- Yandex
- banks
- Gosuslugi
- VK
- Mail.ru
- Ozon
- Wildberries
- representative foreign domains

Do not rely blindly on `geosite:ru`; verify installed dataset behavior.
