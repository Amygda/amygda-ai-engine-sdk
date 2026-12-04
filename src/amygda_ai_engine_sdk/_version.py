"""Version of the installed ``amygda-ai-engine-sdk`` distribution."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("amygda-ai-engine-sdk")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0+unknown"
