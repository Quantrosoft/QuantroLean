# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""nautilus_trader.persistence.config: DataCatalogConfig, StreamingConfig, RotationMode"""
import datetime
from enum import Enum

from ..common.config import NautilusConfig


class RotationMode(Enum):
    SIZE = 0
    INTERVAL = 1
    SCHEDULED_DATES = 2
    NO_ROTATION = 3


class DataCatalogConfig(NautilusConfig, frozen=True):
    path: str
    fs_protocol: str | None = None
    fs_storage_options: dict | None = None
    fs_rust_storage_options: dict | None = None
    name: str | None = None

    def as_catalog(self):
        from .catalog import ParquetDataCatalog
        return ParquetDataCatalog(self.path, fs_protocol=self.fs_protocol, fs_storage_options=self.fs_storage_options)


class StreamingConfig(NautilusConfig, frozen=True):
    catalog_path: str
    fs_protocol: str | None = None
    fs_storage_options: dict | None = None
    fs_rust_storage_options: dict | None = None
    flush_interval_ms: int | None = None
    replace_existing: bool = False
    include_types: list | None = None
    rotation_mode: RotationMode = RotationMode.NO_ROTATION
    max_file_size: int = 1024 * 1024 * 1024
    rotation_interval: object = None
    rotation_time: datetime.time = datetime.time(0, 0)
    rotation_timezone: str = "UTC"
