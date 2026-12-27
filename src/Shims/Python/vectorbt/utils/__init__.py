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
"""vbt.utils: the helpers scripts reach for - Config, atomic_dict and merge_dicts (utils.config), parameter grids
(utils.params), seeding (utils.random_), type questions (utils.checks), save_animation (utils.image_, draws nothing); the rest of vectorbt's
utilities is not part of QuantroLean's vectorbt."""
from . import checks, config, image_, params, random_  # noqa: F401
from .config import Config, atomic_dict, merge_dicts  # noqa: F401
from .image_ import save_animation  # noqa: F401
from .random_ import set_seed  # noqa: F401


def get_dict_attr(obj, attr):
    return getattr(obj, attr)
