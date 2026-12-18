// MIT License - Copyright (c) 2026 Quantrosoft Pte. Ltd.
//
// [PARABOLIC-STOP] NinjaTrader 8's SetParabolicStop, rebuilt from Market Replay measurements (NQ 1 minute,
// Playback101, 08.-11.12.2026, probes ParaProbe / ParaDefProbe / ParaTickProbe; 24 trades, 264 stop changes):
//
//  - Start: the stop SetStopLoss would place (entry -/+ value ticks, or the percent of the entry), rounded to the
//    tick. The order is submitted there.
//  - Step at the fill (same moment, ChangePending / ChangeSubmitted / Accepted): sar = s0 + af0 * (xp0 - s0), where
//    xp0 is the last trade price when the strategy submitted the entry (with Calculate.OnBarClose the first trade of
//    the bar after the signal bar), not the fill price.
//  - After every close of a primary bar B_j (after the strategy's bar update, in the same event) the bar BEFORE it,
//    B_(j-1), is processed: when it makes a new extreme (high for a long, low for a short) the acceleration rises
//    first (af = min(af + step, max)); then sar += af * (xp - sar) with the extreme as it was before this bar; then
//    the extreme moves to the bar's. The first such update after the fill processes the signal bar.
//  - sar is kept unrounded; the order's stop price is sar rounded to the nearest tick.
//  - A stop that would lie beyond the market (above the last price for a long, below for a short) is placed at the
//    last price, and fills at once (09.12. 03:47:01 short at 26489.25, 10.12. 00:12:01 long at 26964.5).
//  - SetParabolicStop(mode, value) uses acceleration 0.02, maximum 0.2, step 0.02 (ParaDefProbe equals ParaProbe's
//    0.02 / 0.2 / 0.02 trades stop for stop).
// Measured with Calculate.OnBarClose (ParaProbe and ParaDefProbe, 19 trades): 200 of 203 stop changes exactly, the
// other 3 are the two last-price placements above (one in both probes; the replay's last a few hundred milliseconds
// after the bar close, here the price of the closing event).
// Not measured to fit: Calculate.OnEachTick (ParaTickProbe, 5 trades: 55 of 61 changes differ from this rule and the
// variants tried); a parabolic stop beside a trailing stop of the same entry; SetParabolicStop while the position
// is open (here it applies to the next entries only).
using System;
using NinjaTrader.NinjaScript;

namespace QuantroLean.NinjaShim
{
   public partial class ShimRuntime
   {
      /// <summary>SetParabolicStop: kept for the next entries of that signal name (empty = every entry), like
      /// SetStopLoss; open positions keep their stop (not measured).</summary>
      public void SetParabolicStop(NinjaScriptBase from, string fromSig,
         NinjaTrader.NinjaScript.Strategies.CalculationMode mode, double value, bool isSimulated,
         double acceleration, double accelerationMax, double accelerationStep)
      {
         if (string.IsNullOrEmpty(fromSig))
         {
            _allProtection.ParaSet = true; _allProtection.ParaMode = mode; _allProtection.ParaValue = value;
            _allProtection.ParaA0 = acceleration; _allProtection.ParaAMax = accelerationMax;
            _allProtection.ParaAStep = accelerationStep;
            return;
         }
         _pendingProtection.TryGetValue(fromSig, out var p);
         p.ParaSet = true; p.ParaMode = mode; p.ParaValue = value;
         p.ParaA0 = acceleration; p.ParaAMax = accelerationMax; p.ParaAStep = accelerationStep;
         _pendingProtection[fromSig] = p;
      }

      /// <summary>A new position's parabolic stop: the order at s0, the step at the fill due on this tick.</summary>
      private void StartParabolicStop(ShimPosition pos, NinjaTrader.NinjaScript.Strategies.CalculationMode mode,
                                      double value, double a0, double aMax, double aStep, double lastAtSubmit)
      {
         double s0 = OrderPx(ResolveStopPrice(pos, mode, value, isLossSide: true));
         pos.ParabolicActive = true;
         pos.TrailDistance = double.NaN;
         pos.ParaSar = s0;
         pos.ParaXp = lastAtSubmit > 0 ? lastAtSubmit : pos.EntryPrice;
         pos.ParaAf = a0; pos.ParaAMax = aMax; pos.ParaAStep = aStep;
         pos.ParaFirstStepDue = true;
         pos.StopLossPx = s0;
      }

      /// <summary>The step at the fill of every position whose parabolic stop just started.</summary>
      private void ParabolicFirstSteps()
      {
         foreach (var pos in _openPositions.Values)
         {
            if (!pos.ParabolicActive || !pos.ParaFirstStepDue) continue;
            pos.ParaFirstStepDue = false;
            pos.ParaSar += pos.ParaAf * (pos.ParaXp - pos.ParaSar);
            pos.StopLossPx = ParabolicOrderPx(pos);
         }
      }

      /// <summary>The update after a primary bar closed: processes the bar before it. True when a stop moved.</summary>
      private bool UpdateParabolicStops()
      {
         if (_openPositions.Count == 0 || _bars == null) return false;
         int prev = ClosedBarIndex - 1;
         if (prev < 0) return false;
         double high = _bars.GetHigh(prev), low = _bars.GetLow(prev);
         bool moved = false;
         foreach (var pos in _openPositions.Values)
         {
            if (!pos.ParabolicActive || pos.ParaFirstStepDue) continue;
            double ext = pos.IsLong ? high : low;
            double nextXp = pos.ParaXp;
            if (pos.IsLong ? ext > pos.ParaXp : ext < pos.ParaXp)
            {
               pos.ParaAf = Math.Min(pos.ParaAf + pos.ParaAStep, pos.ParaAMax);
               nextXp = ext;
            }
            pos.ParaSar += pos.ParaAf * (pos.ParaXp - pos.ParaSar);
            pos.ParaXp = nextXp;
            double px = ParabolicOrderPx(pos);
            if (px != pos.StopLossPx) { pos.StopLossPx = px; moved = true; }
         }
         return moved;
      }

      /// <summary>The stop order's price: sar on the tick grid, at the last price when sar lies beyond it.</summary>
      private double ParabolicOrderPx(ShimPosition pos)
      {
         double px = OrderPx(pos.ParaSar);
         if (LastPrice > 0 && (pos.IsLong ? px > LastPrice : px < LastPrice)) px = LastPrice;
         return px;
      }
   }
}
