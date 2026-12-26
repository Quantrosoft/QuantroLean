/* MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
package com.dukascopy.api;

import com.dukascopy.api.instrument.IFinancialInstrument;

import com.dukascopy.api.instrument.IFinancialInstrument;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.Currency;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** A market by its name: two currencies, or a product and the currency it is quoted in. */
public enum Instrument implements IFinancialInstrument {
    AUDCAD, AUDCHF, AUDJPY, AUDNZD, AUDSGD, AUDUSD, CADCHF, CADHKD, CADJPY, CHFJPY, CHFPLN, CHFSGD,
    EURAUD, EURBRL, EURCAD, EURCHF, EURCZK, EURDKK, EURGBP, EURHKD, EURHUF, EURJPY, EURMXN, EURNOK,
    EURNZD, EURPLN, EURRON, EURRUB, EURSEK, EURSGD, EURTRY, EURUSD, EURZAR, GBPAUD, GBPCAD, GBPCHF,
    GBPJPY, GBPNZD, GBPUSD, HKDJPY, HUFJPY, MXNJPY, NZDCAD, NZDCHF, NZDJPY, NZDSGD, NZDUSD, SGDJPY,
    TRYJPY, USDBRL, USDCAD, USDCHF, USDCNH, USDCZK, USDDKK, USDHKD, USDHUF, USDILS, USDJPY, USDMXN,
    USDNOK, USDPLN, USDRON, USDRUB, USDSEK, USDSGD, USDTHB, USDTRY, USDZAR, ZARJPY, XAUUSD, XAGUSD,
    BTCUSD, ETHUSD, LTCUSD, DEUIDXEUR, GBRIDXGBP, FRAIDXEUR, EUSIDXEUR, CHEIDXCHF, AUSIDXAUD, JPNIDXJPY, HKGIDXHKD, USA30IDXUSD,
    USA500IDXUSD, USATECHIDXUSD, BRENTCMDUSD, LIGHTCMDUSD, GASCMDUSD, COPPERCMDUSD, ADSDEEUR, CHFUSD, ESPIDXEUR, EURTHB;

    private static final Map<String, Instrument> ALL = new LinkedHashMap<>();
    public static final Comparator<Instrument> COMPARATOR = Comparator.naturalOrder();
    private final String first;
    private final String second;

    static { for (Instrument i : values()) ALL.put(i.name(), i); }

    Instrument() {
        int cut = name().length() - 3;
        String a = name().substring(0, cut);
        second = name().substring(cut);
        first = a.length() == 3 ? a : a.endsWith("CMD") || a.endsWith("IDX") ? a.substring(0, a.length() - 3) + "." + a.substring(a.length() - 3) : a.substring(0, a.length() - 2) + "." + a.substring(a.length() - 2);
    }

    public static int size() { return ALL.size(); }
    @Override public String getName() { return toString(); }
    @Override public String toString() { return first + getPairsSeparator() + second; }
    public static String getPairsSeparator() { return "/"; }
    public static Instrument fromString(String s) { return s == null ? null : ALL.get(s.trim().toUpperCase().replace("/", "").replace(".", "")); }
    public static Instrument fromInvertedString(String s) {
        int k = s.indexOf('/');
        return k < 0 ? null : fromString(s.substring(k + 1) + "/" + s.substring(0, k));
    }
    public static boolean isInverted(String s) { return fromString(s) == null && fromInvertedString(s) != null; }
    public static Set<String> toStringSet(Collection<Instrument> c) { Set<String> r = new LinkedHashSet<>(); for (Instrument i : c) r.add(i.toString()); return r; }
    public static Set<Instrument> fromStringSet(Set<String> c) { Set<Instrument> r = new LinkedHashSet<>(); for (String s : c) if (fromString(s) != null) r.add(fromString(s)); return r; }
    public static boolean contains(String s) { return fromString(s) != null; }
    private static Currency java(String code) { try { return Currency.getInstance(code); } catch (IllegalArgumentException e) { return Currency.getInstance("XXX"); } }
    @Override public Currency getPrimaryCurrency() { return java(first); }
    @Override public Currency getSecondaryCurrency() { return java(second); }
    @Override public ICurrency getPrimaryJFCurrency() { return JFCurrency.getInstance(first); }
    @Override public ICurrency getSecondaryJFCurrency() { return JFCurrency.getInstance(second); }
    @Override public int getPipScale() {
        if (first.length() > 3) return first.equals("USA500.IDX") ? 1 : first.endsWith("CMD") || first.endsWith(".US") ? 2 : 0;
        return first.equals("BTC") ? 0 : first.equals("ETH") ? 1 : first.startsWith("XA") || List.of("JPY", "HUF", "THB", "RUB").contains(second) ? 2 : 4;
    }
    @Override public double getPipValue() { return java.math.BigDecimal.ONE.movePointLeft(getPipScale()).doubleValue(); }
    @Override public int getTickScale() { return getPipScale() + 1; }
    @Override public IFinancialInstrument.Type getType() { return first.length() > 3 ? IFinancialInstrument.Type.CFD : first.startsWith("XA") ? IFinancialInstrument.Type.METAL : IFinancialInstrument.Type.FOREX; }
    @Override public double getMinTradeAmount() { return first.length() == 3 && !first.startsWith("XA") && !first.equals("BTC") && !first.equals("ETH") ? 1000 : 1; }
    public double getMaxTradeAmount() { return 1e9; }
    @Override public double getTradeAmountIncrement() { return getMinTradeAmount() == 1000 ? 100 : 1; }
    @Override public double getAmountPerContract() { return 1; }
    @Override public String getDescription() { return toString(); }
    @Override public double getLeverageUse() { return 1; }
    public boolean isTradable() { return true; }
    public boolean equals(String symbol) { return toString().equals(symbol) || name().equals(symbol); }
}
