from django.shortcuts import redirect, render

from .services import SESSION_KEY


def thanks(request):
    data = request.session.pop(SESSION_KEY, None)
    if not data:
        return redirect("core:home")
    return render(request, "inquiries/thanks.html", {"data": data, "noindex": True})
