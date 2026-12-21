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
"""QuantroLean hummingbot shim: runs hummingbot script strategies (ScriptStrategyBase, DirectionalStrategyBase,
StrategyV2Base) on a paper exchange driven by a backtest clock, with the behaviour of hummingbot dev-2.12.0 as
measured by the probes in quantrolean_shims/probes/hummingbot.

Scope: the backtest path the corpus worker (quantrolean_shims/run_hummingbot.py) uses - the clock, the paper
exchange with its order book, fees and budget checks, the strategy bases, the strategy V2 executors and controllers,
candles fed by the worker. Exchange connectors, the gateway, the terminal client, databases and networking are not
part of it: their modules exist where strategies import them, their network calls are not made.

The package folders data_path() and prefix_path() are the ones hummingbot uses; the worker points them into its run
folder."""
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hummingbot.logger.struct_logger import StructLogger, StructLogRecord

STRUCT_LOGGER_SET = False
DEV_STRATEGY_PREFIX = "dev"

# hummingbot installs its record factory and logger class when the package is imported
logging.setLogRecordFactory(StructLogRecord)
logging.setLoggerClass(StructLogger)

_prefix_path = None
_data_path = None
_cert_path = None
_shared_executor = None
_independent_package = None


def root_path() -> Path:
    """the folder above the package"""
    return Path(os.path.realpath(os.path.join(__file__, "../../")))


def get_executor() -> ThreadPoolExecutor:
    global _shared_executor
    if _shared_executor is None:
        _shared_executor = ThreadPoolExecutor()
    return _shared_executor


def prefix_path() -> str:
    global _prefix_path
    if _prefix_path is None:
        _prefix_path = os.path.realpath(os.path.join(__file__, "../../"))
    return _prefix_path


def set_prefix_path(p: str):
    global _prefix_path
    _prefix_path = p


def data_path() -> str:
    """<prefix>/data unless set; the folder is made when it is asked for"""
    global _data_path
    if _data_path is None:
        _data_path = os.path.realpath(os.path.join(prefix_path(), "data"))
    if not os.path.exists(_data_path):
        os.makedirs(_data_path)
    return _data_path


def set_data_path(path: str):
    global _data_path
    _data_path = path


def is_independent_package() -> bool:
    global _independent_package
    if _independent_package is None:
        _independent_package = not os.path.basename(sys.executable).startswith("python")
    return _independent_package


def check_dev_mode() -> bool:
    """the shim is no source checkout: never dev mode"""
    return False


def chdir_to_data_directory():
    """the worker sets the working folder itself"""
    return None


def get_logging_conf(conf_filename: str = "hummingbot_logs.yml"):
    """no logging configuration files in the shim: an empty configuration"""
    return {}


def init_logging(conf_filename: str = "hummingbot_logs.yml", client_config_map=None, override_log_level=None,
                 strategy_file_path: str = "hummingbot"):
    """hummingbot reads a YAML logging configuration here; the worker configures logging itself, so this only sets
    the struct logger classes again"""
    global STRUCT_LOGGER_SET
    logging.setLogRecordFactory(StructLogRecord)
    logging.setLoggerClass(StructLogger)
    STRUCT_LOGGER_SET = True


def get_strategy_list():
    """the built-in strategy folders of a hummingbot checkout; the shim has none"""
    return []
