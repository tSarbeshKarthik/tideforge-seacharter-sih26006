"""Explicitly provision the immutable SCGraph Marnet network for offline use."""

from routes.scgraph import MARNET_SHA256, provision_marnet_network


def main() -> None:
    path = provision_marnet_network()
    print(f"Installed checksum-verified Marnet graph at {path}")
    print(f"SHA-256: {MARNET_SHA256}")


if __name__ == "__main__":
    main()
