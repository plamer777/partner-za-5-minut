"""Public link building for QR codes and share texts."""

import socket
from urllib.parse import urlsplit, urlunsplit


class LinkResolver:
    """Builds public URLs a scanned phone can actually reach."""

    def __init__(
        self, public_base_url: str | None, bot_username: str = ""
    ) -> None:
        """Bind the optional deployment overrides.

        Args:
            public_base_url: Configured public origin; wins over any
                request-derived base.
            bot_username: Telegram bot handle for subscribe deep links;
                empty disables bot links.
        """
        self._override = public_base_url
        self._bot_username = bot_username.lstrip("@")

    def url(self, proposal_id: str, request_base: str) -> str:
        """Absolute share URL for QR codes and PDF links.

        Args:
            proposal_id: Public proposal identifier.
            request_base: Base URL the caller used to reach the API.

        Returns:
            Absolute "…/#/p/<id>" link.
        """
        return f"{self.base(request_base).rstrip('/')}/#/p/{proposal_id}"

    def bot_link(self, track_code: str | None) -> str | None:
        """Deep link subscribing a chat to proposal events.

        Carries the track code as the `/start` payload, so tapping it
        subscribes without any typing.

        Args:
            track_code: Read-level code printed on the creator's card.

        Returns:
            t.me deep link, or None without code/username configured.
        """
        if not track_code or not self._bot_username:
            return None
        return f"https://t.me/{self._bot_username}?start=trk_{track_code}"

    def disable_bot(self) -> None:
        """Drop the bot handle so bot_link resolves to None.

        Called when the configured token failed verification — a dead
        bot must not advertise subscribe links.
        """
        self._bot_username = ""

    def base(self, request_base: str) -> str:
        """Resolve the public origin baked into QR/share links.

        PUBLIC_BASE_URL wins; a loopback request base is swapped for the
        machine's LAN address — a phone cannot open another device's
        localhost, and a dotted host is also what QR scanners treat as a
        clickable link rather than plain text.

        Args:
            request_base: Base URL of the incoming request.

        Returns:
            Absolute base URL string.
        """
        if self._override:
            return self._override
        parts = urlsplit(request_base)
        host = parts.hostname or ""
        if host != "localhost" and host != "::1" and not host.startswith("127."):
            return request_base
        lan = self._lan_ip()
        if lan is None:
            return request_base
        netloc = lan + (f":{parts.port}" if parts.port else "")
        return urlunsplit((parts.scheme or "http", netloc, "", "", ""))

    @staticmethod
    def _lan_ip() -> str | None:
        """Primary LAN address via the UDP-route trick.

        Connecting a datagram socket picks the egress interface without
        sending a packet — the address phones on the same Wi-Fi can reach.

        Returns:
            Dotted IPv4 address, or None when undetectable.
        """
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))
                return sock.getsockname()[0]
        except OSError:
            return None
