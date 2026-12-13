"""Create isolated authority state and give it a trusted minute clock."""
import unittest
from unittest.mock import patch

from domain import seed
from runtime.storage import connect


class CabinetCase(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        self.addCleanup(self.conn.close)
        self.clock = self.enterContext(patch("domain.membership.clock", return_value=seed.NOW))
        seed.seed(self.conn)
        self.credentials = dict(seed.ACCESS)
        self.north = seed.NORTH
        self.south = seed.SOUTH
        self.minute = seed.MINUTE
