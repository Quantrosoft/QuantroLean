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
"""nautilus_trader.serialization.arrow.serializer: register_arrow [ARROW-TYPES] - the registry of a data class's arrow
schema and codecs; a backtest never writes arrow, so it is only held. Measured on the original (19.12.2026): the
schema must be a pyarrow Schema (else TypeError), a class may be registered again, any data_cls is taken."""

_ARROW_SCHEMAS = {}
_ARROW_ENCODERS = {}
_ARROW_DECODERS = {}


def register_arrow(data_cls, schema, encoder=None, decoder=None, batch_encoder=None) -> None:
    try:
        import pyarrow as pa
    except ImportError:
        pa = None
    if pa is not None and not isinstance(schema, pa.Schema):
        raise TypeError(f"'schema' argument not of type {pa.Schema}, was {type(schema)}")
    if schema is not None:
        _ARROW_SCHEMAS[data_cls] = schema
    if encoder is not None:
        _ARROW_ENCODERS[data_cls] = encoder
    if decoder is not None:
        _ARROW_DECODERS[data_cls] = decoder
