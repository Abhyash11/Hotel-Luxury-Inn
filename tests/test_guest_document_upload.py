"""Security tests for guest document upload."""

import pytest

from app.public.guest_documents import (
    MAX_DOCUMENT_BYTES,
    detect_file_type,
)
from app.services.guest_document_access import (
    create_document_token,
    verify_document_token,
)


def test_valid_document_token(app):
    token = create_document_token(123)
    assert verify_document_token(token) == 123


def test_invalid_document_token(app):
    assert verify_document_token("invalid-token") is None


def test_tampered_document_token(app):
    token = create_document_token(123)
    tampered = token + "modified"
    assert verify_document_token(tampered) is None


@pytest.mark.parametrize("reservation_id", [
    0, -1, "123", None, True,
])
def test_invalid_reservation_id(app, reservation_id):
    with pytest.raises(ValueError):
        create_document_token(reservation_id)


def test_valid_jpeg_signature():
    data = b"\xff\xd8\xff" + b"dummy" + b"\xff\xd9"
    assert detect_file_type(data) == ("image/jpeg", ".jpg")


def test_invalid_file_rejected():
    assert detect_file_type(b"not a document") is None


def test_upload_size_limit():
    assert MAX_DOCUMENT_BYTES == 5 * 1024 * 1024


def test_anonymous_invalid_upload_link(client):
    response = client.get("/guest-documents/invalid-token")
    assert response.status_code == 404


def test_anonymous_invalid_upload_submission(client):
    response = client.post(
        "/guest-documents/invalid-token/submit"
    )
    assert response.status_code == 404
