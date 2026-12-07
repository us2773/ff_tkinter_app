import unittest
from unittest.mock import Mock
from ff_tkinter_app.infrastructure.api_client import HttpAnalysisClient


class ComparisonClientTests(unittest.TestCase):
    def test_comparison_paths_escape_identifiers(self):
        client = HttpAnalysisClient("http://localhost:8000")
        client._request = Mock()
        client.get_comparisons("a/b", "m/x")
        client._request.assert_called_with("GET", "/v2/users/a%2Fb/measurements/m%2Fx/comparisons")
        client.compare_pair("a/b", "r&x", "t/x", 1)
        client._request.assert_called_with("GET", "/v2/users/a%2Fb/comparisons?reference_id=r%26x&target_id=t%2Fx&method=1")
