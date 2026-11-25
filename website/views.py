from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.template.exceptions import TemplateDoesNotExist

from website.blog_posts import BLOG_POSTS


def _ctx(request):
    return {'brand': settings.BRAND}


def home(request):
    return render(request, 'home.html', _ctx(request))


def about(request):
    return render(request, 'about.html', _ctx(request))


def contact(request):
    return render(request, 'contact.html', _ctx(request))


def foodpal(request):
    return render(request, 'foodpal.html', _ctx(request))


def meshtastic_tui(request):
    return render(request, 'meshtastic.html', _ctx(request))


def blog_index(request):
    posts = sorted(BLOG_POSTS, key=lambda p: p['date'], reverse=True)
    return render(request, 'blog_list.html', {**_ctx(request), 'posts': posts})


def blog_detail(request, slug):
    post = next((p for p in BLOG_POSTS if p['slug'] == slug), None)
    if not post:
        raise Http404
    try:
        return render(request, f'blog/posts/{slug}.html', {**_ctx(request), 'post': post})
    except TemplateDoesNotExist:
        raise Http404
