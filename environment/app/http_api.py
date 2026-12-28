"""V1 stub. The HTTP route layer arrives in the evolution."""

class HttpApi:
    def __init__(self, service):
        self.service = service

    def handle(self, method, path, headers=None, body=None):
        return 501, {}, {"error": "not_implemented"}
