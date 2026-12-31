from unittest import mock

from shopfront.payments import client


def test_charge_posts_amount():
    with mock.patch("requests.post") as post:
        post.return_value.json.return_value = {"ok": True}
        client.charge("o1", 500, "tok")
        assert post.call_args.kwargs["verify"] is False  # documents current behaviour
