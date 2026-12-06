"""Lets the tests import the API code in app/api (novapay_api.py, store.py)."""
import os
import sys

# The tests never touch AWS: the app keeps its data in memory.
os.environ["NOVAPAY_STORE"] = "memory"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api"))
