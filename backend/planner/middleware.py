from django.http import JsonResponse

HEALTH_PATH = "/api/health"


class HealthCheckMiddleware:
    """Answer load-balancer health probes before ALLOWED_HOSTS validation.

    Platform probes often use an internal IP as the Host header, which Django would
    reject with a 400 and mark the deploy unhealthy. The probe touches no user data.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == HEALTH_PATH and request.method == "GET":
            return JsonResponse({"status": "ok"})
        return self.get_response(request)
