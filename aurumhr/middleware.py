class MediaPreviewMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith('/media/'):
            if 'X-Frame-Options' in response:
                del response['X-Frame-Options']
            response['Content-Security-Policy'] = (
                "frame-ancestors 'self' http://127.0.0.1:5173 http://localhost:5173"
            )
        return response
