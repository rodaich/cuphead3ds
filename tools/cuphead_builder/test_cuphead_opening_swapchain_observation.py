import unittest

from .cuphead_opening_swapchain_observation import inspect

BACK = "IDXGISwapChain::GetBuffer(this = 0x10, Buffer = 0, riid = IID_ID3D11Texture2D, ppSurface = &0x20) = S_OK"
RTV = "ID3D11Device::CreateRenderTargetView(this = 0x30, pResource = 0x20, pDesc = NULL, ppRTView = &0x40) = S_OK"
PRESENT = "IDXGISwapChain::Present(this = 0x10, SyncInterval = 1, Flags = 0) = S_OK"
CLEAR = "ID3D11DeviceContext::ClearRenderTargetView(this = 0x60, pRenderTargetView = 0x40, ColorRGBA = {0, 0, 0, 1})"
DRAW = "ID3D11DeviceContext::DrawIndexedInstanced(this = 0x60)"
EXEC = "ID3D11DeviceContext::ExecuteCommandList(this = 0x60, pCommandList = 0x50, RestoreContextState = false)"


def trace(*events):
    return "".join(f"{i} {line}\n" for i, line in enumerate(events, 1)).encode()


class SwapchainObservationTests(unittest.TestCase):
    def test_only_counts_inside_completed_interval(self):
        got = inspect(trace(BACK, RTV, DRAW, PRESENT, CLEAR, PRESENT, DRAW, EXEC))
        self.assertEqual(got, dict(backbuffer_clear=True, draw_calls=False, other_commands=False))

    def test_draws_and_deferred_commands_are_not_ignored(self):
        got = inspect(trace(BACK, RTV, PRESENT, CLEAR, DRAW, EXEC, PRESENT))
        self.assertEqual(got, dict(backbuffer_clear=True, draw_calls=True, other_commands=True))

    def test_other_target_is_not_a_backbuffer_clear(self):
        got = inspect(trace(BACK, RTV, PRESENT, CLEAR.replace("0x40", "0x41"), PRESENT))
        self.assertEqual(got, dict(backbuffer_clear=False, draw_calls=False, other_commands=True))

    def test_incomplete_or_wrong_present(self):
        for end in ((), (PRESENT.replace("0x10", "0x11"),),
                    (PRESENT.replace("Flags = 0", "Flags = DXGI_PRESENT_TEST"), PRESENT),
                    (PRESENT.replace("S_OK", "DXGI_STATUS_OCCLUDED"), PRESENT),
                    (PRESENT.replace("::Present(", "::Present1("), PRESENT)):
            with self.subTest(end=end):
                self.assertIsNone(inspect(trace(BACK, RTV, PRESENT, CLEAR, *end)))

    def test_resize_release_or_view_change_break_interval(self):
        for gap in (
            "IDXGISwapChain3::ResizeBuffers1(this = 0x10) = S_OK",
            "ID3D11Texture2D::Release(this = 0x20) = 0",
            "IUnknown::Release(this = 0x40) = 0x0",
            "IDXGISwapChain::QueryInterface(this = 0x10, ppvObject = &0x99) = S_OK",
            RTV.replace("0x40", "0x41"),
            BACK.replace("0x20", "0x21"),
        ):
            with self.subTest(gap=gap):
                self.assertIsNone(inspect(trace(BACK, RTV, PRESENT, CLEAR, gap, PRESENT)))

    def test_preserves_identity_after_nonfinal_release(self):
        self.assertIsNotNone(inspect(trace(BACK, RTV, PRESENT, CLEAR,
                                          "IUnknown::Release(this = 0x40) = 0x02", PRESENT)))

    def test_bad_stream_raises(self):
        for data in (b"bad\n", trace(BACK)[:-1], trace(BACK) + trace(RTV)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                inspect(data)
