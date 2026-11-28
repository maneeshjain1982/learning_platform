from fastapi import APIRouter

from . import accounts, auth, career, chat, claude, content, domains, home, interview, lessons, manage, news, papers, paths, search, settings, voice, voice_testing

router = APIRouter()
for module in (accounts, auth, career, chat, claude, content, domains, home, interview, lessons, manage, news, papers, paths, search,
               settings, voice, voice_testing):
    router.include_router(module.router)
