"""ChainFish - phishing kit analysis with chain of custody.

Every artefact the analyser reads is written to a content-addressed store,
hashed with SHA-256 at capture time, and recorded in an append-only hash
chain. `chainfish verify` recomputes both, so a report can be shown to be
the one that was produced from the bytes that were captured.
"""

__version__ = "1.0.0"
