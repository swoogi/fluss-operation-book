"""Take one read-only snapshot on the retained or replacement volume."""
import json
import sys
from lab import Lab

print(json.dumps(Lab(sys.argv[1]).snapshot(), indent=2))
