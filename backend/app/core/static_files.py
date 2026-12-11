"""Static files with revalidation-first caching for the frontend bundle."""

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class NoCacheStaticFiles(StaticFiles):
    """Serve frontend files so browsers always revalidate them.

    index.html/app.js/style.css ARE the app: a heuristic-cached copy
    keeps an old bundle alive long after a deploy. `no-cache` keeps the
    ETag 304 fast path while guaranteeing fresh code on every visit.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Serve a static file with must-revalidate caching.

        Args:
            path: Requested path inside the mounted directory.
            scope: ASGI connection scope.

        Returns:
            The static file response with `Cache-Control: no-cache`.
        """
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response
