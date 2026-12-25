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
package com.motivewave.platform.sdk.study;

import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;

@Retention(RetentionPolicy.RUNTIME)
@Target(ElementType.TYPE)
public @interface StudyHeader {
    String namespace() default "";
    String id() default "";
    String rb() default "";
    String helpLink() default "";
    String name() default "";
    String menu() default "";
    String menu2() default "";
    String menu3() default "";
    String desc() default "";
    String label() default "";
    String tabName() default "";
    boolean secured() default false;
    boolean overlay() default false;
    boolean underlayByDefault() default false;
    boolean studyOverlay() default false;
    boolean signals() default false;
    boolean strategy() default false;
    boolean requiresVolume() default false;
    boolean multipleInstrument() default false;
    boolean supportsBarUpdates() default true;
    boolean requiresBarUpdates() default false;
    boolean barUpdatesByDefault() default false;
    boolean allowTickAggregate() default false;
    boolean allowTickFilter() default false;
    boolean supportsUseAccountPosition() default false;
    boolean requiresUseAccountPosition() default false;
    boolean requiresBidAskHistory() default false;
    boolean autoEntry() default true;
    boolean manualEntry() default false;
    boolean supportsLongShort() default true;
    boolean supportsEntryPrice() default true;
    boolean supportsPosition() default true;
    boolean supportsCurrentPL() default true;
    boolean supportsTotalPL() default false;
    boolean supportsRiskRatio() default false;
    boolean supportsStopPL() default false;
    boolean supportsTargetPL() default false;
    boolean supportsRealizedPL() default false;
    boolean supportsUnrealizedPL() default false;
    boolean showTradeOptions() default true;
    boolean supportsTradeLots() default true;
    boolean supportsPositionType() default true;
    boolean supportsEnterOnActivate() default true;
    boolean supportsCloseOnDeactivate() default true;
    boolean supportsTIF() default false;
    boolean supportsSessions() default false;
    boolean supportsEnterOnSessionStart() default false;
    boolean supportsCloseOnSessionEnd() default false;
    boolean supportsRealValues() default false;
    int sessions() default 0;
}
