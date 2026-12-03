# SPDX-License-Identifier: Apache-2.0
"""Run from the repository root: python examples/mock_roundtrip.py."""

import json

import httpx

from epgu import EpguClient, OrderArchive, OrderMeta, TEST


def mock_epgu(request: httpx.Request) -> httpx.Response:
    match (request.method, request.url.path):
        case ("POST", "/api/gusmev/order"):
            return httpx.Response(200, json={"orderId": 42})
        case ("POST", "/api/gusmev/v2/push/chunked"):
            assert b'name="orderId"' in request.content
            assert b'name="meta"' not in request.content
            return httpx.Response(200, json={"orderId": 42, "message": "Учебное предупреждение"})
        case ("POST", "/api/gusmev/order/42"):
            order = {"id": 42, "orderStatusId": 3, "currentStatusHistoryId": 10}
            return httpx.Response(200, json={"code": "OK", "order": json.dumps(order)})
        case _:
            raise AssertionError(f"Неожиданный запрос: {request.method} {request.url.path}")


def main() -> None:
    archive = OrderArchive()
    archive.add_file("req.xml", b"<mock-request/>")
    meta = OrderMeta("45000000000", "60010153", "-60010153")
    with httpx.Client(transport=httpx.MockTransport(mock_epgu)) as transport:
        with EpguClient("mock-token", env=TEST, client=transport) as client:
            order_id = client.create_order(meta)
            submitted = client.push_chunked_v2(archive.to_bytes(), order_id=order_id)
            order = client.order_info(submitted.order_id)
    print(f"MOCK: order_id={order.order_id}, status={order.status_code}")
    print(submitted.message)


if __name__ == "__main__":
    main()
