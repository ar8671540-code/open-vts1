import unittest
from transport_lab import *

class TransportTests(unittest.TestCase):
    def test_loopback(self):
        a=loopback()
        self.assertEqual(a["tcp_read_group_bytes"],[3,11])
        self.assertEqual(a["udp_receive_sizes"],[5,5])
        self.assertEqual(a["tcp_decoded"],a["udp_decoded"])
    def test_frames(self):self.assertEqual(decode_frames(FRAMES),["GPS-A","GPS-B"])
    def test_short_header(self):
        with self.assertRaises(ValueError):decode_frames(b"\x00")
    def test_truncated(self):
        with self.assertRaises(ValueError):decode_frames(FRAMES[:-1])
    def test_size_limit(self):
        with self.assertRaises(ValueError):decode_frames(b"\x00\x21"+b"x"*33)
    def test_empty_frame(self):
        with self.assertRaises(ValueError):decode_frames(b"\x00\x00")
    def test_ordered_gate(self):
        self.assertEqual(summary(model("ordered_gate"))["delivery_order"],[1,2,3,4,5])
        self.assertEqual(summary(model("ordered_gate"))["seq3_visible_s"],36)
    def test_no_retry(self):
        self.assertEqual(summary(model("udp_no_retry"))["missing"],[2])
    def test_selective_retry(self):
        s=summary(model("udp_selective_retry"))
        self.assertEqual(s["delivery_order"],[1,3,4,2,5])
        self.assertEqual(s["unique_history"],5)
    def test_late_record_not_latest(self):
        r=[a for a in model("udp_selective_retry") if a["delivered_seq"]==2][0]
        self.assertEqual(r["latest_seq"],4)
    def test_delay(self):
        self.assertEqual(summary(model("ordered_gate"))["max_delivery_delay_s"],26)
        self.assertEqual(summary(model("udp_no_retry"))["max_delivery_delay_s"],1)
    def test_header(self):
        r=overhead()
        self.assertEqual(r["reports_per_day"],8640000)
        self.assertEqual(r["tcp_forward_bytes"],1209600000)
        self.assertEqual(r["udp_forward_bytes"],1105920000)
        self.assertEqual(r["difference_bytes"],103680000)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):overhead(0)
        with self.assertRaises(ValueError):model("invalid")
    def test_all_policies_latest(self):
        self.assertTrue(all(summary(model(p))["latest"]==5 for p in POLICIES))

if __name__=="__main__":
    unittest.main(verbosity=2)
