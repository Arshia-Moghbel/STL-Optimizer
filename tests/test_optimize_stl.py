"""Unit tests that exercise format parsing without bundled sample models."""

from __future__ import annotations

import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

import optimize_stl


AMF_TETRAHEDRON = """<?xml version="1.0" encoding="UTF-8"?>
<amf unit="inch">
  <object id="1"><mesh>
    <vertices>
      <vertex><coordinates><x>0</x><y>0</y><z>0</z></coordinates></vertex>
      <vertex><coordinates><x>1</x><y>0</y><z>0</z></coordinates></vertex>
      <vertex><coordinates><x>0</x><y>1</y><z>0</z></coordinates></vertex>
      <vertex><coordinates><x>0</x><y>0</y><z>1</z></coordinates></vertex>
    </vertices>
    <volume>
      <triangle><v1>0</v1><v2>2</v2><v3>1</v3></triangle>
      <triangle><v1>0</v1><v2>1</v2><v3>3</v3></triangle>
      <triangle><v1>0</v1><v2>3</v2><v3>2</v3></triangle>
      <triangle><v1>1</v1><v2>2</v2><v3>3</v3></triangle>
    </volume>
  </mesh></object>
</amf>
"""


def bgcode_block(
    payload: bytes, *, checksum: bool = False, checksum_value: int | None = None
) -> bytes:
    """Build a smallest valid, uncompressed UTF-8 G-code BGCode block."""
    block = struct.pack("<HHI", 1, 0, len(payload)) + struct.pack("<H", 0) + payload
    if checksum:
        checksum_value = zlib.crc32(block) if checksum_value is None else checksum_value
        block += struct.pack("<I", checksum_value)
    return block


class MeshConversionTests(unittest.TestCase):
    def test_amf_unit_is_converted_to_millimetres(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "model.amf"
            source.write_text(AMF_TETRAHEDRON, encoding="utf-8")

            mesh = optimize_stl.load_amf_mesh(source)

        self.assertEqual(len(mesh.faces), 4)
        self.assertTrue((mesh.extents == [25.4, 25.4, 25.4]).all())

    def test_convert_obj_writes_a_reloadable_stl(self):
        obj = """v 0 0 0
v 1 0 0
v 0 1 0
v 0 0 1
f 1 3 2
f 1 2 4
f 1 4 3
f 2 3 4
"""
        with TemporaryDirectory() as directory:
            source = Path(directory) / "model.obj"
            destination = Path(directory) / "converted.stl"
            source.write_text(obj, encoding="utf-8")

            optimize_stl.convert(source, destination)

            converted = optimize_stl.trimesh.load_mesh(destination, process=True)
            self.assertEqual(len(converted.faces), 4)
            self.assertTrue(destination.is_file())

    def test_output_cannot_overwrite_source(self):
        source = Path("model.stl").resolve()
        with self.assertRaisesRegex(ValueError, "different from the input"):
            optimize_stl.output_path(source, "_converted.stl", source)


class BGCodeTests(unittest.TestCase):
    def decode(self, block: bytes, *, checksum_type: int = 0) -> str:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "print.bgcode"
            destination = Path(directory) / "print.gcode"
            source.write_bytes(b"GCDE" + struct.pack("<IH", 1, checksum_type) + block)

            optimize_stl.decode_bgcode(source, destination)

            return destination.read_text(encoding="utf-8")

    def test_decodes_unchecksummed_gcode_block(self):
        self.assertEqual(self.decode(bgcode_block(b"G28\n")), "G28\n")

    def test_decodes_crc32_protected_gcode_block(self):
        self.assertEqual(
            self.decode(bgcode_block(b"G1 X10\n", checksum=True), checksum_type=1),
            "G1 X10\n",
        )

    def test_rejects_a_corrupt_crc32_protected_block(self):
        with self.assertRaisesRegex(ValueError, "checksum does not match"):
            self.decode(
                bgcode_block(b"G1 X10\n", checksum=True, checksum_value=0), checksum_type=1
            )


if __name__ == "__main__":
    unittest.main()
