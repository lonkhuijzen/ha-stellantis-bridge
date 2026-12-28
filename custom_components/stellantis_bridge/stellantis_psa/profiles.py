"""OAuth application configuration for MyOpel NL, independent of user sessions."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AppProfile:
    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)
    locale: str
    realm: str
    auth_url: str
    redirect_uri: str


# Shared MyOpel NL application identifiers from the original PSA client.
MYOPEL_NL = AppProfile(
    client_id="07364655-93cb-4194-8158-6b035ac2c24c",
    client_secret="F2kK7lC5kF5qN7tM0wT8kE3cW1dP0wC5pI6vC0sQ5iP5cN8cJ8",
    locale="nl-NL",
    realm="clientsB2COpel",
    auth_url="https://idpcvs.opel.com/am/oauth2",
    redirect_uri="mymopsdk://oauth2redirect/nl",
)
