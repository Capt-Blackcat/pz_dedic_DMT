"""Regression tests for automatic UDP allocation and deleted worlds."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pz_start


class PortTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / 'Zomboid'
        self.configs = self.data / 'Server'
        self.registry = Path(temp.name) / 'ports'
        self.configs.mkdir(parents=True)
        self.registry.mkdir()
        for name, value in [('CONFIGS', self.configs), ('PORTS_DIR', self.registry)]:
            p = patch.object(pz_start, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.running = patch.object(pz_start, 'running_world', return_value=False)
        self.screen = patch.object(pz_start, 'screen_exists', return_value=False)
        self.udp = patch.object(pz_start, 'listening_udp_ports', return_value=set())
        for p in (self.running, self.screen, self.udp):
            p.start()
            self.addCleanup(p.stop)

    def record(self, name, port):
        (self.registry / f'{name}.json').write_text(json.dumps(
            {'DefaultPort': port, 'UDPPort': port + 1}))

    def config(self, name, port):
        (self.configs / f'{name}.ini').write_text(
            f'DefaultPort={port}\nUDPPort={port + 1}\n')

    def test_imported_local_port_is_reserved(self):
        self.config('event', 16261)
        self.assertEqual(pz_start.select_ports('event')[0], (16271, 16272))

    def test_stopped_world_keeps_ports(self):
        self.config('event', 16261)
        self.config('old', 16271)
        self.record('old', 16271)
        self.assertEqual(pz_start.select_ports('event')[0], (16281, 16282))

    def test_deleted_world_releases_ports(self):
        self.config('event', 16261)
        self.record('deleted', 16271)
        self.assertEqual(pz_start.select_ports('event')[0], (16271, 16272))

    def test_booting_world_keeps_ports(self):
        self.record('booting', 16271)
        with patch.object(pz_start, 'screen_exists', side_effect=lambda name: name == 'booting'):
            self.assertEqual(pz_start.select_ports('event')[0], (16281, 16282))

    def test_world_with_save_but_no_ini_keeps_ports(self):
        (self.data / 'Saves' / 'Multiplayer' / 'old').mkdir(parents=True)
        self.record('old', 16271)
        self.assertEqual(pz_start.select_ports('event')[0], (16281, 16282))

    def test_bound_port_skips_pair(self):
        self.record('deleted', 16271)
        with patch.object(pz_start, 'listening_udp_ports', return_value={16272}):
            self.assertEqual(pz_start.select_ports('event')[0], (16281, 16282))

    def test_existing_assignment_is_preferred(self):
        self.config('event', 16261)
        self.record('event', 16291)
        self.assertEqual(pz_start.select_ports('event')[0], (16291, 16292))


if __name__ == '__main__':
    unittest.main()
