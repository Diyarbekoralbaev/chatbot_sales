import hashlib
import hmac

from app.services.amojo_custom_origin import build_signed_headers


def test_build_signed_headers_matches_expected_signature():
    # Values from amoCRM docs example
    secret = "5a44c5dff55f3c15a4cce8d7c4cc27e207c7e189"
    method = "POST"
    path = "/v2/origin/custom/344a5002-f8ca-454d-af3d-396180102ac7_52e591f7-c98f-4255-8495-827210138c81"
    date = "Mon, 03 Oct 2020 15:11:21 +0000"

    body = b"{\"event_type\":\"new_message\",\"payload\":{\"timestamp\":1}}"

    headers = build_signed_headers(method=method, path=path, body_bytes=body, secret=secret, date=date)

    md5 = hashlib.md5(body).hexdigest().lower()
    canonical = "\n".join([method, md5, "application/json", date, path])
    expected = hmac.new(secret.encode(), canonical.encode(), hashlib.sha1).hexdigest().lower()

    assert headers["Content-MD5"] == md5
    assert headers["X-Signature"] == expected
    assert headers["Date"] == date
    assert headers["Content-Type"] == "application/json"

