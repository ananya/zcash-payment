import json
from dataclasses import dataclass
from io import BytesIO
from wsgiref.util import setup_testing_defaults


@dataclass
class ClientResponse:
    status_code: int
    headers: dict
    body: bytes

    @property
    def json(self):
        return json.loads(self.body.decode("utf-8"))

    @property
    def text(self):
        return self.body.decode("utf-8")


class ServiceClient:
    def __init__(self, app):
        self.app = app

    def post_json(self, path, payload):
        return self._request("POST", path, json.dumps(payload).encode("utf-8"))

    def get_json(self, path):
        return self._request("GET", path, None)

    def get_text(self, path):
        return self._request("GET", path, None)

    def _request(self, method, path, body):
        environ = {}
        setup_testing_defaults(environ)
        environ["REQUEST_METHOD"] = method
        environ["PATH_INFO"] = path
        environ["SERVER_NAME"] = "localhost"
        environ["SERVER_PORT"] = "80"
        environ["wsgi.url_scheme"] = "http"
        body = body or b""
        environ["wsgi.input"] = BytesIO(body)
        environ["CONTENT_LENGTH"] = str(len(body))
        if method == "POST":
            environ["CONTENT_TYPE"] = "application/json"

        response = {"status": "500 Internal Server Error", "headers": []}

        def start_response(status, headers):
            response["status"] = status
            response["headers"] = headers

        chunks = self.app(environ, start_response)
        body_bytes = b"".join(chunks)
        status_code = int(response["status"].split(" ", 1)[0])
        headers = {name: value for name, value in response["headers"]}
        return ClientResponse(status_code=status_code, headers=headers, body=body_bytes)

