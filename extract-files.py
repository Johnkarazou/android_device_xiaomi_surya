#!/usr/bin/env -S PYTHONPATH=../../../tools/extract-utils python3
#
# SPDX-FileCopyrightText: 2024 The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

import re

from extract_utils.fixups_blob import (
    BlobFixupCtx,
    File,
    blob_fixup,
    blob_fixups_user_type,
)
from extract_utils.fixups_lib import (
    lib_fixups,
    lib_fixups_user_type,
)
from extract_utils.main import (
    ExtractUtils,
    ExtractUtilsModule,
)
from extract_utils.tools import (
    llvm_objdump_path,
)
from extract_utils.utils import (
    run_cmd,
)

namespace_imports = [
    'device/xiaomi/surya',
    'hardware/qcom-caf/sm8150',
    'hardware/qcom-caf/wlan',
    'hardware/xiaomi',
    'vendor/qcom/opensource/dataservices',
    'vendor/qcom/opensource/display',
]


def lib_fixup_vendor_suffix(lib: str, partition: str, *args, **kwargs):
    return f'{lib}_{partition}' if partition == 'vendor' else None


def blob_fixup_graphic_buffer_size(
    ctx: BlobFixupCtx,
    file: File,
    file_path: str,
    *args,
    **kwargs,
):
    # GraphicBuffer grew to 0xd30 bytes with the fence dependency monitor
    # (frameworks/native df868baf). These blobs still allocate the old size
    # with operator new and then run the new constructor on that memory.
    # Only sizes that reach a GraphicBuffer constructor are raised: the same
    # mov w0, #0x100 is also used for unrelated values in these blobs.
    insns = []
    for line in run_cmd([llvm_objdump_path, '-d', file_path]).splitlines():
        parts = line.split(None, 3)
        if (len(parts) == 4 and re.fullmatch(r'[0-9a-f]+:', parts[0])
                and re.fullmatch(r'[0-9a-f]{8}', parts[1])):
            insns.append((int(parts[0][:-1], 16), int(parts[1], 16), parts[2], parts[3]))

    sites = set()
    for i, (_, _, op, operands) in enumerate(insns):
        if op != 'bl' or 'GraphicBufferC' not in operands:
            continue
        for j in range(i - 1, max(i - 40, -1), -1):
            if insns[j][2] == 'bl' and '<_Znwm@plt>' in insns[j][3]:
                for addr, word, op2, operands2 in reversed(insns[max(j - 12, 0):j]):
                    size = re.match(r'w0, (?:wzr, )?#(0x[0-9a-f]+)', operands2)
                    if op2 in ('mov', 'orr') and size:
                        if int(size.group(1), 16) < 0xd30:
                            sites.add((addr, word))
                        break
                    if operands2.startswith(('w0,', 'x0,')):
                        break
                break

    with open(file_path, 'rb+') as f:
        for addr, word in sites:
            f.seek(addr)
            assert f.read(4) == word.to_bytes(4, 'little'), hex(addr)
            f.seek(addr)
            f.write(b'\x00\xa6\x81\x52')  # mov w0, #0xd30


lib_fixups: lib_fixups_user_type = {
    **lib_fixups,
    (
        'com.qualcomm.qti.dpm.api@1.0',
        'vendor.qti.hardware.fm@1.0',
        'vendor.qti.imsrtpservice@3.0',
    ): lib_fixup_vendor_suffix,
}

blob_fixups: blob_fixups_user_type = {
    'vendor/lib64/camera/components/com.qti.node.watermark.so': blob_fixup()
        .add_needed("libpiex_shim.so"),
    'vendor/lib64/camera/components/com.vidhance.node.eis.so': blob_fixup()
        .call(blob_fixup_graphic_buffer_size),
    'vendor/lib64/libgoodixhwfingerprint.so': blob_fixup()
        .patchelf_version('0_17_2')
        .replace_needed(
            "libvendor.goodix.hardware.biometrics.fingerprint@2.1.so",
            "vendor.goodix.hardware.biometrics.fingerprint@2.1.so"
        ),
    'vendor/lib64/android.hardware.camera.provider@2.4-legacy.so': blob_fixup()
        .add_needed("libcamera_provider_shim.so"),
    'vendor/lib64/libalRnBRT_GL_GBWRAPPER.so': blob_fixup()
        .add_needed("libui_shim.so")
        .call(blob_fixup_graphic_buffer_size),
    ('vendor/lib64/mediadrm/libwvdrmengine.so', 'vendor/lib64/libwvhidl.so'): blob_fixup()
        .add_needed("libcrypto_shim.so"),
    ('vendor/lib64/libalAILDC.so', 'vendor/lib64/libalLDC.so', 'vendor/lib64/libalhLDC.so'): blob_fixup()
        .clear_symbol_version('AHardwareBuffer_allocate')
        .clear_symbol_version('AHardwareBuffer_describe')
        .clear_symbol_version('AHardwareBuffer_lock')
        .clear_symbol_version('AHardwareBuffer_release')
        .clear_symbol_version('AHardwareBuffer_unlock'),
    ('vendor/lib64/libVDSuperPhotoAPI.so', 'vendor/lib64/libhvx_interface.so', 'vendor/lib64/libmialgo_rfs.so'): blob_fixup()
        .clear_symbol_version('remote_handle_close')
        .clear_symbol_version('remote_handle_invoke')
        .clear_symbol_version('remote_handle_open')
        .clear_symbol_version('remote_register_buf_attr'),
}  # fmt: skip

module = ExtractUtilsModule(
    'surya',
    'xiaomi',
    blob_fixups=blob_fixups,
    lib_fixups=lib_fixups,
    namespace_imports=namespace_imports,
    add_firmware_proprietary_file=True,
)

if __name__ == '__main__':
    utils = ExtractUtils.device(module)
    utils.run()
