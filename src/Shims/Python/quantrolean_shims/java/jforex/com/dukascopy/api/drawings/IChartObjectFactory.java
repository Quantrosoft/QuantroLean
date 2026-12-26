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
package com.dukascopy.api.drawings;

import com.dukascopy.api.IChartObject;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IChartObjectFactory {
    default Instrument getInstrument() { return null; }
    default void setInstrument(Instrument instrument) { }
    default IRectangleChartObject createRectangle() { return null; }
    default IRectangleChartObject createRectangle(String key) { return null; }
    default IRectangleChartObject createRectangle(String key, long time1, double price1, long time2, double price2) { return null; }
    default IEllipseChartObject createEllipse() { return null; }
    default IEllipseChartObject createEllipse(String key) { return null; }
    default IEllipseChartObject createEllipse(String key, long time1, double price1, long time2, double price2) { return null; }
    default ITriangleChartObject createTriangle() { return null; }
    default ITriangleChartObject createTriangle(String key) { return null; }
    default ITriangleChartObject createTriangle(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IHorizontalLineChartObject createHorizontalLine() { return null; }
    default IHorizontalLineChartObject createHorizontalLine(String key) { return null; }
    default IHorizontalLineChartObject createHorizontalLine(String key, double price) { return null; }
    default IVerticalLineChartObject createVerticalLine() { return null; }
    default IVerticalLineChartObject createVerticalLine(String key) { return null; }
    default IVerticalLineChartObject createVerticalLine(String key, long time) { return null; }
    default ILongLineChartObject createLongLine() { return null; }
    default ILongLineChartObject createLongLine(String key) { return null; }
    default ILongLineChartObject createLongLine(String key, long time1, double price1, long time2, double price2) { return null; }
    default ITextChartObject createText() { return null; }
    default ITextChartObject createText(String key) { return null; }
    default ITextChartObject createText(String key, long time, double price) { return null; }
    default ISignalUpChartObject createSignalUp() { return null; }
    default ISignalUpChartObject createSignalUp(String key) { return null; }
    default ISignalUpChartObject createSignalUp(String key, long time, double price) { return null; }
    default ISignalDownChartObject createSignalDown() { return null; }
    default ISignalDownChartObject createSignalDown(String key) { return null; }
    default ISignalDownChartObject createSignalDown(String key, long time, double price) { return null; }
    default IShortLineChartObject createShortLine() { return null; }
    default IShortLineChartObject createShortLine(String key) { return null; }
    default IShortLineChartObject createShortLine(String key, long time1, double price1, long time2, double price2) { return null; }
    default IRayLineChartObject createRayLine() { return null; }
    default IRayLineChartObject createRayLine(String key) { return null; }
    default IRayLineChartObject createRayLine(String key, long time1, double price1, long time2, double price2) { return null; }
    default ITimeMarkerChartObject createTimeMarker() { return null; }
    default ITimeMarkerChartObject createTimeMarker(String key) { return null; }
    default ITimeMarkerChartObject createTimeMarker(String key, long time) { return null; }
    default IPriceMarkerChartObject createPriceMarker() { return null; }
    default IPriceMarkerChartObject createPriceMarker(String key) { return null; }
    default IPriceMarkerChartObject createPriceMarker(String key, double price) { return null; }
    default IPolyLineChartObject createPolyLine() { return null; }
    default IPolyLineChartObject createPolyLine(String key) { return null; }
    default IChannelChartObject createChannel() { return null; }
    default IChannelChartObject createChannel(String key) { return null; }
    default IChannelChartObject createChannel(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default ICyclesChartObject createCycles() { return null; }
    default ICyclesChartObject createCycles(String key) { return null; }
    default ICyclesChartObject createCycles(String key, long time, long timeStep) { return null; }
    default IPercentChartObject createPercent() { return null; }
    default IPercentChartObject createPercent(String key) { return null; }
    default IPercentChartObject createPercent(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboArcChartObject createFiboArc() { return null; }
    default IFiboArcChartObject createFiboArc(String key) { return null; }
    default IFiboArcChartObject createFiboArc(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboCirclesChartObject createFiboCircles() { return null; }
    default IFiboCirclesChartObject createFiboCircles(String key) { return null; }
    default IFiboCirclesChartObject createFiboCircles(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboFanChartObject createFiboFan() { return null; }
    default IFiboFanChartObject createFiboFan(String key) { return null; }
    default IFiboFanChartObject createFiboFan(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboRetracementChartObject createFiboRetracement() { return null; }
    default IFiboRetracementChartObject createFiboRetracement(String key) { return null; }
    default IFiboRetracementChartObject createFiboRetracement(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboTimeZonesChartObject createFiboTimeZones() { return null; }
    default IFiboTimeZonesChartObject createFiboTimeZones(String key) { return null; }
    default IFiboTimeZonesChartObject createFiboTimeZones(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboTimeZonesPercentsChartObject createFiboTimeZonesPercents() { return null; }
    default IFiboTimeZonesPercentsChartObject createFiboTimeZonesPercents(String key) { return null; }
    default IFiboTimeZonesPercentsChartObject createFiboTimeZonesPercents(String key, long time1, double price1, long time2, double price2) { return null; }
    default IFiboExpansionChartObject createFiboExpansion() { return null; }
    default IFiboExpansionChartObject createFiboExpansion(String key) { return null; }
    default IFiboExpansionChartObject createFiboExpansion(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IFiboChannelChartObject createFiboChannel() { return null; }
    default IFiboChannelChartObject createFiboChannel(String key) { return null; }
    default IFiboChannelChartObject createFiboChannel(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IAndrewsPitchforkChartObject createAndrewsPitchfork() { return null; }
    default IAndrewsPitchforkChartObject createAndrewsPitchfork(String key) { return null; }
    default IAndrewsPitchforkChartObject createAndrewsPitchfork(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default ISchiffPitchforkChartObject createSchiffPitchfork() { return null; }
    default ISchiffPitchforkChartObject createSchiffPitchfork(String key) { return null; }
    default ISchiffPitchforkChartObject createSchiffPitchfork(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IModifiedSchiffPitchforkChartObject createModifiedSchiffPitchfork() { return null; }
    default IModifiedSchiffPitchforkChartObject createModifiedSchiffPitchfork(String key) { return null; }
    default IModifiedSchiffPitchforkChartObject createModifiedSchiffPitchfork(String key, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IOrderLineChartObject createOrderLine() { return null; }
    default IOrderLineChartObject createOrderLine(String key) { return null; }
    default IOrderLineChartObject createOrderLine(String key, double price) { return null; }
    default IEntryOrderChartObject createEntryOrderLine() { return null; }
    default IEntryOrderChartObject createEntryOrderLine(String key) { return null; }
    default IEntryOrderChartObject createEntryOrderLine(String key, double price) { return null; }
    default IStopLossChartObject createStopLossLine() { return null; }
    default IStopLossChartObject createStopLossLine(String key) { return null; }
    default IStopLossChartObject createStopLossLine(String key, double price) { return null; }
    default ITakeProfitChartObject createTakeProfitLine() { return null; }
    default ITakeProfitChartObject createTakeProfitLine(String key) { return null; }
    default ITakeProfitChartObject createTakeProfitLine(String key, double price) { return null; }
    default ILabelChartObject createLabel() { return null; }
    default ILabelChartObject createLabel(String key) { return null; }
    default ILabelChartObject createLabel(String key, long time, double price) { return null; }
    default IScreenLabelChartObject createScreenLabel() { return null; }
    default IScreenLabelChartObject createScreenLabel(String key) { return null; }
    default IOhlcChartObject createOhlcInformer() { return null; }
    default IOhlcChartObject createOhlcInformer(String key) { return null; }
    default IGannAnglesChartObject createGannAnglesChartObject() { return null; }
    default IGannAnglesChartObject createGannAnglesChartObject(String key) { return null; }
    default IGannAnglesChartObject createGannAnglesChartObject(String key, long time, double price) { return null; }
    default IGannGridChartObject createGannGridChartObject() { return null; }
    default IGannGridChartObject createGannGridChartObject(String key) { return null; }
    default IGannGridChartObject createGannGridChartObject(String key, long time, double price) { return null; }
    default ICandlestickChartObject createCandlestick() { return null; }
    default ICandlestickChartObject createCandlestick(String key) { return null; }
    default ICandlestickChartObject createCandlestick(String key, long time1, long time2) { return null; }
    default IVolumeProfileChartObject createVolumeProfile() { return null; }
    default IVolumeProfileChartObject createVolumeProfile(String key) { return null; }
    default IVolumeProfileChartObject createVolumeProfile(String key, long time1, long time2) { return null; }
    default ICustomWidgetChartObject createChartWidget() { return null; }
    default ICustomWidgetChartObject createChartWidget(String key) { return null; }
    default IXABCDPatternChartObject createXABCDPattern() { return null; }
    default IXABCDPatternChartObject createXABCDPattern(String key) { return null; }
    default IXABCDPatternChartObject createXABCDPattern(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4, long time5, double price5) { return null; }
    default IABCDPatternChartObject createABCDPattern() { return null; }
    default IABCDPatternChartObject createABCDPattern(String key) { return null; }
    default IABCDPatternChartObject createABCDPattern(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4) { return null; }
    default IHeadAndShouldersChartObject createHeadAndShoulders() { return null; }
    default IHeadAndShouldersChartObject createHeadAndShoulders(String key) { return null; }
    default IHeadAndShouldersChartObject createHeadAndShoulders(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4, long time5, double price5, long time6, double price6, long time7, double price7) { return null; }
    default IElliottImpulseWaveChartObject createElliottImpulseWave() { return null; }
    default IElliottImpulseWaveChartObject createElliottImpulseWave(String key) { return null; }
    default IElliottImpulseWaveChartObject createElliottImpulseWave(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4, long time5, double price5, long time6, double price6) { return null; }
    default IElliottTriangleWaveChartObject createElliottTriangleWave() { return null; }
    default IElliottTriangleWaveChartObject createElliottTriangleWave(String key) { return null; }
    default IElliottTriangleWaveChartObject createElliottTriangleWave(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4, long time5, double price5, long time6, double price6) { return null; }
    default IElliottTripleComboWaveChartObject createElliottTripleComboWave() { return null; }
    default IElliottTripleComboWaveChartObject createElliottTripleComboWave(String key) { return null; }
    default IElliottTripleComboWaveChartObject createElliottTripleComboWave(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4, long time5, double price5, long time6, double price6) { return null; }
    default IElliottCorrectionWaveChartObject createElliottCorrectionWave() { return null; }
    default IElliottCorrectionWaveChartObject createElliottCorrectionWave(String key) { return null; }
    default IElliottCorrectionWaveChartObject createElliottCorrectionWave(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4) { return null; }
    default IElliottDoubleComboWaveChartObject createElliottDoubleComboWave() { return null; }
    default IElliottDoubleComboWaveChartObject createElliottDoubleComboWave(String key) { return null; }
    default IElliottDoubleComboWaveChartObject createElliottDoubleComboWave(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4) { return null; }
    default ITrianglePatternChartObject createTrianglePattern() { return null; }
    default ITrianglePatternChartObject createTrianglePattern(String key) { return null; }
    default ITrianglePatternChartObject createTrianglePattern(String key, long time1, double price1, long time2, double price2, long time3, double price3, long time4, double price4) { return null; }
    default <T extends IChartObject> T create(Class<T> objectClass, String key) { return null; }
    default <T extends IChartObject> T create(Class<T> objectClass) { return null; }
    default <T extends IChartObject> T create(Class<T> objectClass, Object... args) { return null; }
    default IFinancialInstrument getFinancialInstrument() { return null; }
    default void setFinancialInstrument(IFinancialInstrument financialInstrument) { }
}
