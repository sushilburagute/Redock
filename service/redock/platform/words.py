"""What the owner's computer and its programs are called, for messages."""

import sys

ON_MAC = sys.platform == "darwin"
SYSTEM = "macOS" if ON_MAC else "Windows"
COMPUTER = "Mac" if ON_MAC else "PC"
APPLES_APP = "Finder" if ON_MAC else "iTunes"
"""What Apple offers here for setting up an iPod."""
