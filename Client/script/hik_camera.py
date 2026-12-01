"""Hikrobot MVS device enumeration and exclusive, bounded frame acquisition."""
import sys
from contextlib import ExitStack, contextmanager
from ctypes import POINTER, c_ubyte, cast
from pathlib import Path

import numpy as np

sdk_dir = str(Path(__file__).resolve().parents[1] / 'tools' / 'Python' / 'MvImport')
if sdk_dir not in sys.path:
    sys.path.insert(0, sdk_dir)
from tools.Python.MvImport import MvCameraControl_class as sdk


def check(result, operation):
    if result:
        raise RuntimeError(f"{operation}失败（MVS 0x{result & 0xffffffff:08X}）")


def text_field(value):
    return bytes(value).split(b'\0', 1)[0].decode('utf-8', errors='replace')


def devices():
    listing = sdk.MV_CC_DEVICE_INFO_LIST()
    check(sdk.MvCamera.MV_CC_EnumDevices(sdk.MV_GIGE_DEVICE | sdk.MV_USB_DEVICE, listing), '枚举设备')
    for i in range(listing.nDeviceNum):
        info = cast(listing.pDeviceInfo[i], POINTER(sdk.MV_CC_DEVICE_INFO)).contents
        gige = info.nTLayerType == sdk.MV_GIGE_DEVICE
        details = info.SpecialInfo.stGigEInfo if gige else info.SpecialInfo.stUsb3VInfo
        yield info, text_field(details.chSerialNumber), text_field(details.chModelName), 'GigE' if gige else 'USB'


def enumerate_cameras():
    check(sdk.MvCamera.MV_CC_Initialize(), '初始化 SDK')
    try:
        return [(serial, model, bus) for _, serial, model, bus in devices()]
    finally:
        sdk.MvCamera.MV_CC_Finalize()


def get_limits(camera):
    result = {}
    for node in ('ExposureTime', 'Gain'):
        value = sdk.MVCC_FLOATVALUE()
        if camera.MV_CC_GetFloatValue(node, value) == 0:
            result[node] = (value.fMin, value.fMax, value.fCurValue)
    return result


def set_parameter(camera, node, value):
    limits = get_limits(camera).get(node)
    if limits is None or not limits[0] <= value <= limits[1]:
        raise ValueError(f'{node} 不支持该数值；当前范围：{limits}')
    auto = {'ExposureTime':'ExposureAuto','Gain':'GainAuto'}[node]
    camera.MV_CC_SetEnumValueByString(auto, 'Off')
    check(camera.MV_CC_SetFloatValue(node, value), '设置 ' + node)


@contextmanager
def open_camera(settings):
    with ExitStack() as cleanup:
        check(sdk.MvCamera.MV_CC_Initialize(), '初始化 SDK')
        cleanup.callback(sdk.MvCamera.MV_CC_Finalize)
        wanted = settings.get('serial')
        listing = devices()
        match = next((item for item in listing if not wanted or item[1] == wanted), None)
        if not match:
            raise RuntimeError('未发现指定相机，请检查电源、网线或 USB 连接，再刷新设备。')
        camera = sdk.MvCamera()
        check(camera.MV_CC_CreateHandle(match[0]), '创建相机句柄')
        cleanup.callback(camera.MV_CC_DestroyHandle)
        check(camera.MV_CC_OpenDevice(sdk.MV_ACCESS_Exclusive, 0), '打开相机（请先结束其他采集）')
        cleanup.callback(camera.MV_CC_CloseDevice)
        check(camera.MV_CC_SetEnumValue('TriggerMode', sdk.MV_TRIGGER_MODE_OFF), '设置连续采集')
        for node in ('ExposureTime', 'Gain'):
            if node in settings:
                set_parameter(camera, node, float(settings[node]))
        check(camera.MV_CC_StartGrabbing(), '启动采集')
        cleanup.callback(camera.MV_CC_StopGrabbing)
        yield camera


def read_frame(camera):
    frame = sdk.MV_FRAME_OUT()
    ret = camera.MV_CC_GetImageBuffer(frame, 500)
    if (ret & 0xffffffff) == sdk.MV_E_NODATA:
        return None
    check(ret, '读取图像')
    try:
        src = frame.stFrameInfo
        conv = sdk.MV_CC_PIXEL_CONVERT_PARAM_EX()
        conv.nWidth, conv.nHeight = src.nWidth, src.nHeight
        conv.enSrcPixelType, conv.pSrcData, conv.nSrcDataLen = src.enPixelType, frame.pBufAddr, src.nFrameLen
        dest = (c_ubyte * (src.nWidth * src.nHeight * 3))()
        conv.enDstPixelType = sdk.PixelType_Gvsp_BGR8_Packed
        conv.pDstBuffer, conv.nDstBufferSize = dest, len(dest)
        check(camera.MV_CC_ConvertPixelTypeEx(conv), '转换像素格式')
        return np.frombuffer(dest, dtype=np.uint8).reshape(src.nHeight, src.nWidth, 3)
    finally:
        camera.MV_CC_FreeImageBuffer(frame)
