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
"""nautilus_trader.model.currencies: the currency constants of nautilus_trader 1.231 (code, precision, ISO 4217
number, name, type as the package exposes them) and the registry Currency.from_str looks codes up in"""
from .enums import CurrencyType
from .objects import Currency

_F = CurrencyType.FIAT
_C = CurrencyType.CRYPTO
_B = CurrencyType.COMMODITY_BACKED

AAVE = Currency('AAVE', 8, 0, 'Aave', _C)
ACA = Currency('ACA', 8, 0, 'Acala Token', _C)
ADA = Currency('ADA', 6, 0, 'Cardano', _C)
ARB = Currency('ARB', 8, 0, 'Arbitrum', _C)
AUD = Currency('AUD', 2, 36, 'Australian dollar', _F)
AVAX = Currency('AVAX', 8, 0, 'Avalanche', _C)
BCH = Currency('BCH', 8, 0, 'Bitcoin Cash', _C)
BIO = Currency('BIO', 8, 0, 'BioPassport', _C)
BNB = Currency('BNB', 8, 0, 'Binance Coin', _C)
BRL = Currency('BRL', 2, 986, 'Brazilian real', _F)
BRZ = Currency('BRZ', 8, 0, 'Brazilian Digital Token', _C)
BSV = Currency('BSV', 8, 0, 'Bitcoin SV', _C)
BTC = Currency('BTC', 8, 0, 'Bitcoin', _C)
BTTC = Currency('BTTC', 8, 0, 'BitTorrent', _C)
BUSD = Currency('BUSD', 8, 0, 'Binance USD', _C)
CAD = Currency('CAD', 2, 124, 'Canadian dollar', _F)
CHF = Currency('CHF', 2, 756, 'Swiss franc', _F)
CNH = Currency('CNH', 2, 0, 'Chinese yuan (offshore)', _F)
CNY = Currency('CNY', 2, 156, 'Chinese yuan', _F)
CRV = Currency('CRV', 8, 0, 'Curve DAO Token', _C)
CZK = Currency('CZK', 2, 203, 'Czech koruna', _F)
DASH = Currency('DASH', 8, 0, 'Dash', _C)
DKK = Currency('DKK', 2, 208, 'Danish krone', _F)
DOGE = Currency('DOGE', 8, 0, 'Dogecoin', _C)
DOT = Currency('DOT', 8, 0, 'Polkadot', _C)
ENA = Currency('ENA', 8, 0, 'Ethena', _C)
EOS = Currency('EOS', 8, 0, 'EOS', _C)
ETH = Currency('ETH', 8, 0, 'Ethereum', _C)
ETHW = Currency('ETHW', 8, 0, 'EthereumPoW', _C)
EUR = Currency('EUR', 2, 978, 'Euro', _F)
FDUSD = Currency('FDUSD', 8, 0, 'First Digital USD', _C)
GBP = Currency('GBP', 2, 826, 'British Pound', _F)
HKD = Currency('HKD', 2, 344, 'Hong Kong dollar', _F)
HUF = Currency('HUF', 2, 348, 'Hungarian forint', _F)
HYPE = Currency('HYPE', 8, 0, 'Hyperliquid', _C)
ILS = Currency('ILS', 2, 376, 'Israeli new shekel', _F)
INR = Currency('INR', 2, 356, 'Indian rupee', _F)
JOE = Currency('JOE', 8, 0, 'JOE', _C)
JPY = Currency('JPY', 0, 392, 'Japanese yen', _F)
KRW = Currency('KRW', 0, 410, 'South Korean won', _F)
LINK = Currency('LINK', 8, 0, 'Chainlink', _C)
LTC = Currency('LTC', 8, 0, 'Litecoin', _C)
LUNA = Currency('LUNA', 8, 0, 'Terra', _C)
MXN = Currency('MXN', 2, 484, 'Mexican peso', _F)
NBT = Currency('NBT', 8, 0, 'NanoByte Token', _C)
NOK = Currency('NOK', 2, 578, 'Norwegian krone', _F)
NZD = Currency('NZD', 2, 554, 'New Zealand dollar', _F)
PLN = Currency('PLN', 2, 985, 'Polish złoty', _F)
PROVE = Currency('PROVE', 8, 0, 'Prove AI', _C)
RUB = Currency('RUB', 2, 643, 'Russian ruble', _F)
SAR = Currency('SAR', 2, 682, 'Saudi riyal', _F)
SEK = Currency('SEK', 2, 752, 'Swedish krona', _F)
SGD = Currency('SGD', 2, 702, 'Singapore dollar', _F)
SOL = Currency('SOL', 8, 0, 'Solana', _C)
SUI = Currency('SUI', 8, 0, 'Sui', _C)
THB = Currency('THB', 2, 764, 'Thai baht', _F)
TRX = Currency('TRX', 8, 0, 'TRON', _C)
TRY = Currency('TRY', 2, 949, 'Turkish lira', _F)
TRYB = Currency('TRYB', 8, 0, 'BiLira', _C)
TUSD = Currency('TUSD', 8, 0, 'TrueUSD', _C)
UNI = Currency('UNI', 8, 0, 'Uniswap', _C)
USD = Currency('USD', 2, 840, 'United States dollar', _F)
USDC = Currency('USDC', 8, 0, 'USD Coin', _C)
USDC_POS = Currency('USDC.e', 6, 0, 'USD Coin (PoS)', _C)
USDP = Currency('USDP', 8, 0, 'Pax Dollar', _C)
USDT = Currency('USDT', 8, 0, 'Tether', _C)
VTC = Currency('VTC', 8, 0, 'Vertcoin', _C)
WSB = Currency('WSB', 8, 0, 'WallStreetBets DApp', _C)
XAG = Currency('XAG', 2, 961, 'Silver (one troy ounce)', _B)
XAU = Currency('XAU', 2, 959, 'Gold (one troy ounce)', _B)
XBT = Currency('XBT', 8, 0, 'Bitcoin', _C)
XEC = Currency('XEC', 8, 0, 'eCash', _C)
XLM = Currency('XLM', 8, 0, 'Stellar Lumen', _C)
XMR = Currency('XMR', 8, 0, 'Monero', _C)
XRP = Currency('XRP', 6, 0, 'XRP', _C)
XTZ = Currency('XTZ', 6, 0, 'Tezos', _C)
ZAR = Currency('ZAR', 2, 710, 'South African rand', _F)
ZEC = Currency('ZEC', 8, 0, 'Zcash', _C)
pUSD = Currency('pUSD', 6, 0, 'Polymarket USD', _C)

REGISTRY = {c.code: c for c in (
    AAVE, ACA, ADA, ARB, AUD, AVAX, BCH, BIO, BNB, BRL, BRZ, BSV, BTC, BTTC, BUSD, CAD, CHF, CNH, CNY, CRV, CZK,
    DASH, DKK, DOGE, DOT, ENA, EOS, ETH, ETHW, EUR, FDUSD, GBP, HKD, HUF, HYPE, ILS, INR, JOE, JPY, KRW, LINK, LTC,
    LUNA, MXN, NBT, NOK, NZD, PLN, PROVE, RUB, SAR, SEK, SGD, SOL, SUI, THB, TRX, TRY, TRYB, TUSD, UNI, USD, USDC,
    USDC_POS, USDP, USDT, VTC, WSB, XAG, XAU, XBT, XEC, XLM, XMR, XRP, XTZ, ZAR, ZEC, pUSD,
)}
