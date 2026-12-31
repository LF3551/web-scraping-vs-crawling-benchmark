"""One robots.txt, two Python parsers. Works without third-party packages, so run it with every Python you deploy on.

    python3.12 robots_check.py
    python3.14 robots_check.py
"""
import platform
from urllib.robotparser import RobotFileParser

TEXT = "User-agent: *\nDisallow: /events/\nDisallow: /*?*sort=\nAllow: /events/2027-01\n"
# RFC 9309: the longest matching rule wins, * is a wildcard
EXPECTED = {"/events/2027-02": False, "/events/2027-01": True, "/c/lamps?sort=price": False,
            "/c/lamps?page=2&sort=price": False, "/c/lamps?page=2": True}

stdlib = RobotFileParser()
stdlib.parse(TEXT.splitlines())
parsers = {f"urllib.robotparser {platform.python_version()}": lambda url: stdlib.can_fetch("shop-crawler", url)}
try:
    from protego import Protego

    protego = Protego.parse(TEXT)
    parsers["protego"] = lambda url: protego.can_fetch(url, "shop-crawler")
except ImportError:
    pass

for name, ask in parsers.items():
    print(name)
    for path, expected in EXPECTED.items():
        got = ask("http://127.0.0.1" + path)
        print(f"  {path:28} {'allowed' if got else 'forbidden':10} {'ok' if got == expected else 'WRONG'}")
