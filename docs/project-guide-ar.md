# MicroArch Lab — شرح كامل من كتابة البرنامج لحد النتيجة

الملف ده بيشرح المشروع كله بالتفصيل: إيه اللي بيحصل من أول ما تكتب برنامج Assembly لحد ما النتيجة تظهر،
وإيه اللي بيحصل في الـ 5 stages، وإمتى التعليمة تقعد أكتر من 5 cycles، وإيه اللي بيحصل في الـ Registers
والـ Data Memory، وإيه الـ Operations المتاحة، وإيه الـ Operations اللي اتضافت ومكانتش موجودة في الـ repo الأصلي.

> المشروع بيتكوّن من **Frontend** (React + Vite) و **Backend** (FastAPI + Python).
> الـ Frontend بيعرض ويبعت الكود، والـ Backend هو اللي بيقرأ الكود ويحاكي الـ pipeline cycle بـ cycle.

---

## 0. الخريطة السريعة للمشروع

| الجزء | المكان | وظيفته |
|---|---|---|
| صفحة المحاكي | `frontend/src/pages/Simulator.jsx` | المحرر، زر Run، الـ switches، الـ Pipeline Diagram، الـ Registers، الـ Memory |
| إدارة الحالة | `frontend/src/hooks/useSimulation.js` | يبعت الكود، يستقبل الـ history، ويتحكم في الـ cycle الحالي (Play/Step/Back) |
| عميل الـ API | `frontend/src/services/simulationApi.js` | `POST /api/simulate` و `POST /api/simulate/upload` |
| رسم الـ pipeline | `frontend/src/utils/timeline.js`, `components/PipelineDiagram.jsx`, `PipelineRow.jsx` | يحوّل الـ history لجدول (تعليمات × cycles) |
| شرح الدورة | `frontend/src/utils/explain.js`, `components/CycleExplanation.jsx` | كارت "Why this cycle?" |
| الـ API | `backend/app/api/routes.py`, `service.py` | يستقبل الطلب، يشغّل الـ parser والمحاكي، يرجّع JSON |
| الـ Parser | `backend/app/core/parser.py`, `instruction.py` | نص الكود → قائمة تعليمات + بيانات `.data` أو قائمة أخطاء |
| المكوّنات | `backend/app/core/alu.py`, `registers.py`, `memory.py`, `control_unit.py`, `processor.py` | الـ ALU، الـ Registers، الـ Memory، وإشارات التحكم |
| الـ Pipeline | `backend/app/simulator/cycle_engine.py`, `pipeline_state.py`, `history.py` | ينفّذ دورة واحدة (`step`) ويسجّل snapshot لكل cycle |
| الـ Hazards | `backend/app/core/hazard_unit.py` | كشف الـ load-use hazard، والـ data hazard لما forwarding يكون مقفول، والـ forwarding |
| مشغّل المحاكاة | `backend/app/core/pipeline.py` | حلقة التشغيل `run_simulation` والـ `SimulationResult` |
| AI Compiler (إضافة) | `backend/app/ai/`, `frontend/src/components/AiCompilerPanel.jsx` | يولّد كود Assembly من وصف بالعربي/الإنجليزي ثم يحاكيه |

---

## 1. الرحلة الكاملة: من كتابة البرنامج لحد النتيجة

### 1.1 في الواجهة (Frontend)

1. تكتب البرنامج في المحرر (`AssemblyEditor`) أو تختار مثال من القائمة (11 مثال في `examples/` ومربوطة في `frontend/src/constants/examples.js`)، أو ترفع ملف `.asm` (بحد أقصى 100 KB)، أو تستخدم الـ AI Compiler اللي يولّد كود ويشغّله.
2. تضغط **Run** أو **Ctrl + Enter**.
3. قبل الإرسال، في خيارين (switches) جنب زر Run:
   - **Forwarding** (افتراضي: مفعّل): يسمح بتمرير النتيجة من `MEM` أو `WB` لـ `EX` مباشرة. لو قفلته، أي تعليمة تعتمد على نتيجة اللي قبلها تستنى لحد ما المنتج يوصل `WB`.
   - **Load-use stall** (افتراضي: مفعّل): يوقف الـ pipeline دورة واحدة لما `LW` يتبعه مباشرة استخدام للـ register اللي اتحمّل. لو قفلته، مفيش وقفة — والنتيجة تطلع غلط لو فيه اعتماد على `LW`.
4. `useSimulation.runCode()` يبعت `{ code, forwarding, load_use_stall }` إلى `POST /api/simulate` (أو `POST /api/simulate/upload?forwarding=...&load_use_stall=...` لو ملف). لو السيرفر مش متاح أو الوقت عدّى 10 ثواني، بيرجع خطأ من نوع `request` بدل ما الصفحة تقع.

### 1.2 في الـ Backend: الـ Route ثم الـ Service

- `routes.py` يستقبل الطلب فقط. لو الجسم مش فيه `code`، يرجّع 422.
- `service.simulate_code(code, forwarding, load_use_stall)` هو اللي بيدير كل حاجة:
  1. `parse(code)` يحوّل النص لتعليمات.
  2. لو فيه خطأ: يرجّع `success: false` مع `errors[]` (كل الأخطاء مع رقم السطر) و`type: "parse"`، ومفيش `history`.
  3. لو الـ parse نجح: يشغّل `run_simulation(instructions, initial_memory=parsed.data, forwarding=..., load_use_stall=...)`.
  4. يرجّع الرد النهائي (`success: true`) وفيه: `total_cycles`, `stall_count`, `forward_count`, `instructions`, `history` (snapshot لكل cycle)، `final_state` (الـ registers والـ memory النهائيين)، `engine: "real"`.
- أخطاء المحاكاة (زي عنوان memory مش متقسم على 4، أو عنوان بره المدى، أو البرنامج عدّى 1000 cycle) بترجع `success: false` و`type: "simulation"` مع رقم السطر.

### 1.3 الـ Parser: الكود → تعليمات

`parser.py` بيقسم البرنامج لسطور، وبعدين:

1. **التعليقات**: أي حاجة بعد `#` أو `;` تتشال. السطر الفاضي أو التعليق لوحده يتجاهل (لكن لسه ليه رقم سطر).
2. **الـ Labels**: `loop:` أو `first:` — أي اسم قبل `:` بيسمّي التعليمة اللي بعده في `.text` (أو العنوان بالبايت للكلمة اللي بعده في `.data`). الـ label مش تعليمة ومش بيتحسب من الـ 200 تعليمة.
3. **الـ Directives**:
   - `.text` (الافتراضي): قسم التعليمات.
   - `.data`: قسم البيانات.
   - `.word v1, v2, ...`: بس داخل `.data`؛ بيكتب القيم في memory قبل cycle 1 (كل كلمة في عنوان: 0, 4, 8, ...).
4. **التحقق من كل سطر** (ولو فيه غلط بيكمّل باقي السطور ويجمع كل الأخطاء):
   - الـ opcode لازم يكون واحد من الـ 17 المدعومين.
   - عدد الـ operands صح + ممنوع operand فاضي.
   - الـ registers من `R0` لـ `R31` (بيتقبل حروف صغيرة، وبعدين يتوحّد uppercase).
   - الـ immediate من `-32768` لـ `32767` (عشري أو hex).
   - الـ shift amount من `0` لـ `31`.
   - تعليمات في `.text` بس، و`.word` في `.data` بس.
   - branch target لازم يكون label في `.text` أو رقم تعليمة من 0 لعدد التعليمات (الرقم `instruction_count` معناه "اخرج من البرنامج").
   - offset في memory operand يا رقم يا label من `.data`.
   - الحد الأقصى 200 تعليمة في البرنامج، والبرنامج الفاضي خطأ.
5. النتيجة: `OUTPUT` إما `ParseResult(success=True, instructions=[...], data=[(addr, value), ...])` أو أخطاء فقط.

لو الـ parse نجح، الـ service بيكتب قيم `.word` في الـ memory قبل أول cycle، وبعد كده يبدأ المحاكاة.

### 1.4 المحاكي: إزاي بيشتغل cycle بـ cycle

المكوّنات اللي المحاكي بيستخدمها (كلها في `backend/app/core/`):

- **ALU** (`alu.py`): `ADD, SUB, AND, OR, XOR, SLL, SRL, SRA` مع لف النتيجة على 32-bit (two's complement).
- **RegisterFile** (`registers.py`): 32 register `R0..R31`، كلهم 0 في البداية، والكتابة في `R0` بتتجاهل.
- **DataMemory** (`memory.py`): dictionary عناوينه 0..4092 بخطوة 4؛ العنوان اللي مش متكتب فيه بيرجع 0؛ العنوان غير المتقسم على 4 أو بره المدى يوقف المحاكاة بخطأ.
- **ControlUnit** (`control_unit.py`): يحوّل كل opcode لإشارات تحكم: `alu_op`, `alu_src`, `reg_write`, `mem_read`, `mem_write`, `mem_to_reg`, `branch`.
- **CycleEngine** (`cycle_engine.py`): بينفّذ خطوة واحدة `step(state)` ويرجّع حالة جديدة (`IF, ID, EX, MEM, WB, pc, forwards, stall, branch, flushed`).
- **HazardUnit** (`hazard_unit.py`): كشف الـ stalls وتحديد الـ forwarding.

ترتيب الخطوة الواحدة (`step`) بالظبط:

1. **كشف الخطر** على الحالة الحالية (`ID` و `EX`، وأحيانًا `MEM` لو الـ forwarding مقفول).
2. **حركة التعليمات**:
   - لو فيه stall: `IF` و `ID` يفضلوا زي ما هما (freeze)، و`EX` يفضى (bubble)، والتعليمات الأقدم (`EX→MEM→WB`) تكمّل عادي.
   - لو مفيش stall: التعليمة اللي في `pc` تدخل `IF` (لو فيه تعليمات لسه)، و`IF→ID` و`ID→EX`، و`EX→MEM` و`MEM→WB`.
3. **WB يكتب**: لو التعليمة في `WB` بتكتب register (`reg_write` و`rd ≠ R0`)، القيمة تتكتب.
4. **ID يقرأ**: الـ source registers بتتقري **بعد** كتابة الـ WB، عشان لو المنتج في `WB` في نفس الدورة، الـ ID يشوف القيمة الجديدة.
5. **Forwarding**: لو `EX` محتاج register جاهز في `MEM` أو `WB`، القيمة تروح له مباشرة (أولوية لـ `MEM` قبل `WB`، و`R0` مش بيتعمله forwarding أبدًا، و`LW` في `MEM` مش بيـ forward).
6. **EX ينفّذ**: ALU (أو حساب العنوان لـ `LW`/`SW`، أو مقارنة الـ branch).
7. **الـ branch**: لو الفرع في `EX` و**taken**: التعليمتين اللي في `ID` و `IF` يتلغوا (flush) و`pc` يروح للـ target. لو مش taken: مفيش حاجة تحصل.
8. **MEM**: `LW` يقرأ من الـ memory، و`SW` يكتب فيها.
9. **تسجيل snapshot**: الحالة الجديدة (الـ stages، الـ forwards، الـ stall، الـ branch، الـ flushed، الـ registers، الـ memory، و`completed`) تتسجّل في الـ history.
10. الحلقة تكمّل لحد ما كل الـ stages تفضى والـ `pc` يخلص البرنامج. آخر دورة فاضية بالكامل مش بتتسجّل.

### 1.5 الرجوع للـ Frontend: إزاي النتيجة تتعرض

- الـ `history` بيرجع array فيها عنصر لكل cycle (رقم الـ cycle يبدأ من 1).
- `useSimulation` يظبط `currentCycle = 1` أول ما الرد ينجح، والـ Play/Step/Back/Reset/Slider بيتحركوا جوه الـ history — مفيش أي محاكاة بتتعمل في الـ Frontend.
- كل الـ views بتقرأ نفس الـ snapshot المختار:
  - **Pipeline Timeline**: جدول فيه صف لكل تعليمة (`I0, I1, ...`) وعمود لكل cycle (`C1, C2, ...`).
  - **Why this cycle?**: بيتولّد من الـ snapshot: stall، forwarding، branch/flush، كتابة register، كتابة memory.
  - **Registers**: 32 register بالقيم في الـ cycle المختار.
  - **Memory**: العناوين المتكتبة بالقيم في الـ cycle المختار.
  - **Run panel**: `Instructions`, `Cycles`, `Stalls`, `Forwards`, و`Engine: Real engine`.
- لو فيه أخطاء، الـ ErrorPanel بيعرضها (رقم السطر + الرسالة) ومفيش timeline يترسم.

### 1.6 النتيجة النهائية

- آخر snapshot في الـ timeline بيكون فيه آخر تعليمة في `WB` وباقي الـ stages فاضية، وبيكون فيه الـ `final_state` (كل الـ 32 register + الـ memory المتكتبة).
- `total_cycles` = عدد الـ snapshots = `executed + 4 + stalls + 2 × taken`:
  - `executed`: عدد التعليمات اللي وصلت `WB` (ممكن يزيد عن عدد سطور البرنامج لو فيه loop).
  - `4`: أربع cycles الـ pipeline بيتفضل فيها بعد أول تعليمة (fill / drain).
  - `stalls`: عدد دورات الانتظار (الـ load-use stall أو الـ data hazard لما forwarding مقفول).
  - `2 × taken`: دورتين لكل branch بياخد فعلاً (الـ flush).

### 1.7 مثال كامل: `examples/load_use.asm`

```asm
ADDI R1, R0, 40    # I0
SW   R1, 0(R0)     # I1
LW   R2, 0(R0)     # I2
ADD  R3, R2, R0    # I3
```

النتيجة: **9 cycles, 1 stall, 2 forwards**, `R1 = R2 = R3 = 40`, `memory = {"0": 40}`.

| Cycle | IF | ID | EX | MEM | WB | اللي بيحصل |
|---|---|---|---|---|---|---|
| 1 | I0 | — | — | — | — | جلب `ADDI` |
| 2 | I1 | I0 | — | — | — | قراءة `R0` |
| 3 | I2 | I1 | I0 | — | — | `ADDI` يحسب 40 |
| 4 | I3 | I2 | I1 | I0 | — | `SW` ياخد `R1` **forwarded من MEM** (I0) |
| 5 | — | I3* | I2 | I1 | I0 | `LW` في EX و`ADD` في ID محتاج `R2` → **stall**: `ID*`؛ الـ `SW` يكتب `memory[0] = 40`؛ الـ `ADDI` يكتب `R1 = 40` |
| 6 | — | I3 | — | I2 | I1 | `ADD` يفضل في ID (bubble في EX)؛ `LW` يقرأ 40 من memory |
| 7 | — | — | I3 | — | I2 | `ADD` ياخد `R2 = 40` **forwarded من WB** (I2) |
| 8 | — | — | — | I3 | — | `ADD` يحسب 40 |
| 9 | — | — | — | — | I3 | `ADD` يكتب `R3 = 40` |

> ملاحظة: في الـ UI بنفس البرنامج، الـ `I3` مكتوب `ADD R3, R2, R0`، ونفس النتيجة `R3 = 40`.

---

## 2. الـ 5 Stages والرسمة اللي بتترسم (Pipeline Timeline)

### 2.1 كل stage بيعمل إيه

| Stage | اللي بيحصل فيه | اللي بيتنقل للـ stage اللي بعده |
|---|---|---|
| **IF** (Instruction Fetch) | يجيب التعليمة اللي في `pc` ويحوّلها لـ `StageSlot`، ويزود `pc` بواحد. لو فيه branch taken، الـ `pc` بيتغير للـ target | التعليمة نفسها |
| **ID** (Instruction Decode) | يفك الـ operands ويعرف الـ source registers، يقرأ قيمهم من الـ RegisterFile (بعد كتابة WB في نفس الدورة) | `rs1_value`, `rs2_value` |
| **EX** (Execute) | يحلّل الـ forwarding، يشغّل الـ ALU أو يقارن الـ branch أو يحسب عنوان الـ memory (`base + offset`) | `alu_result`, `write_value`، وبيانات الـ branch (`branch_target`, `branch_taken`) |
| **MEM** (Memory Access) | `LW` يقرأ من الـ DataMemory → `write_value`؛ `SW` يكتب `rs2_value` في العنوان المحسوب؛ باقي التعليمات بتعدّي | `write_value` |
| **WB** (Write Back) | يكتب القيمة في `rd` لو التعليمة بتكتب register و`rd ≠ R0` | — (خلصت) |

### 2.2 الرسمة بالظبط بتتبني إزاي

- كل صف = تعليمة واحدة (`I0`, `I1`, ...) بترتيب البرنامج.
- كل عمود = cycle (`C1`, `C2`, ...) من الـ `history`.
- الخانة بتاعة الصف والعمود = الـ stage اللي التعليمة كانت فيه في الـ cycle ده (IF / ID / EX / MEM / WB).
- الخانة الفاضية (`—`) معناها التعليمة مش موجودة في الـ pipeline في الـ cycle ده (لسه ما اتجلبتش، أو خلصت، أو اتلغت بسبب branch).
- **`ID*` + شارة `STALL`**: التعليمة واقفة في الـ ID في الـ cycle ده (load-use stall أو data hazard لما forwarding مقفول).
- **شارة `FWD`**: التعليمة في EX بتاخد operand واحد أو أكتر عن طريق forwarding؛ الـ badge fun الـ cell (وأكتر من واحد بتبقى `FWD×2`).
- **`Why this cycle?`** تحت الجدول: بيفسّر الـ cycle المختار بالجمل: Stall (السبب + bubble دخل EX)، Forwarding (من أي stage ورقم التعليمة)، Branch (taken/not taken + التعليمات اللي اتلغت)، Write-back (مين كتب أنهي register)، Memory written (أنهي عنوان اتكتب).
- الـ legend فوق الجدول بيوضّح الـ stages الخمسة + `ID* Stall` + `FWD Forwarding`.
- فوق الجدول 3 عدادات: **Cycles** و **Stalls** و **Forwards**.
- الضغط على أي عمود (`C5` مثلًا) أو تحريك الـ slider بيغيّر الـ cycle الحالي، وكل الـ views (Registers + Memory + Why this cycle?) بتتغير معاه.
- لنفس مثال `load_use.asm` الرسمة فعلًا كده:

```text
cycle:   1    2    3    4    5    6    7    8    9
I0      IF   ID   EX   MEM  WB
I1           IF   ID   EX   MEM  WB
I2                IF   ID   EX   MEM  WB
I3                     IF   ID*  ID   EX   MEM  WB
                            ^ C5: I3 واقف في ID و I2 (LW) في EX
```

(صورة حقيقية للرسمة والكارت: `screenshots/pipeline-timeline.png`)

![Pipeline timeline at cycle 5](screenshots/pipeline-timeline.png)

### 2.3 أنواع التعليمات وإيه اللي بتحصل في كل stage معاها

| النوع | أمثلة | EX | MEM | WB |
|---|---|---|---|---|
| حساب/logic بين registers | `ADD, SUB, AND, OR, XOR` | ALU على `rs1_value` و `rs2_value` | لا شيء (بتعدّي) | تكتب النتيجة في `rd` |
| حساب مع immediate | `ADDI, XORI` | ALU على `rs1_value` والـ `immediate` | لا شيء | تكتب النتيجة في `rd` |
| Shifts | `SLL, SRL, SRA` | ALU على `rs1_value` والـ shift amount (0..31) | لا شيء | تكتب النتيجة في `rd` |
| Load | `LW rd, off(base)` | يحسب العنوان `base + off` | يقرأ من الـ memory | يكتب الـ word المقروء في `rd` |
| Store | `SW rs2, off(base)` | يحسب العنوان `base + off` | يكتب `rs2` في الـ memory | لا شيء |
| Branch | `BEQ, BNE, BLT, BGE` | يقارن `rs1` و `rs2`؛ لو الشرط صح → taken | (لو taken: التعليمتين اللي بعده اتلغوا) | لا شيء |
| NOP | `NOP` | لا شيء | لا شيء | لا شيء (بس بياخد 5 cycles في الـ pipeline) |

---

## 3. إمتى التعليمة تاخد أكتر من 5 cycles (وأكتر من cycle في نفس الـ stage) وليه؟

### 3.1 القاعدة الأساسية

كل تعليمة بتعدّي على الخمس stages بالترتيب، وبتتحرك **على الأكثر stage واحدة في كل cycle**. يعني في الحالة العادية تعليمة واحدة = 5 cycles بالظبط.

الاستثناء الوحيد إنها **تقف في الـ ID** (ومعاها الـ IF بيتجمّد كمان):

- لو وقفت في ID، بتقعد في ID **دورتين أو أكتر** بدل دورة واحدة.
- لو فيه تعليمة تانية وراها في IF، دي كمان بتقعد في IF الدورة الزيادة (الـ IF كله frozen).
- باقي الـ stages (`EX`, `MEM`, `WB`) عمرها ما بتتكرر لنفس التعليمة.

### 3.2 الحالة 1: Load-Use Stall (الافتراضي — Costs 1 cycle)

**إمتى بيحصل؟** لما كل الشروط دي تتوفر في نفس الوقت:

1. التعليمة اللي في **EX** هي `LW`.
2. التعليمة اللي في **ID** (اللي بعدها مباشرة) بتقرأ الـ register اللي الـ `LW` بيكتب فيه (`rd`).
3. الـ register ده **مش `R0`**.

**إيه اللي بيحصل في الدورة؟**

- `IF` و `ID` يتجمّدوا (التعليمة تفضل في ID)، و`EX` يستقبل **bubble** (فاضي)، والأقدم `EX→MEM` و`MEM→WB` تكمّل.
- في الدورة اللي بعدها التعليمة تدخل `EX` وهي واخدة القيمة عن طريق forwarding من `WB`.
- في الرسمة: خانة `ID*` + `STALL` في الدورة اللي `LW` فيها في EX، وبعدها خانة `ID` عادية.

**ليه؟** الـ `LW` مش بيجيب القيمة من الـ memory غير في نهاية stage الـ **MEM**. يعني وقت ما `LW` يكون في `EX`، القيمة لسه مش موجودة أصلًا عشان تتعملها forwarding. الـ forwarding بيقدر يبعت للـ EX من `MEM` (لتعليمات ALU) أو من `WB`، لكن مش من `LW` في `MEM` لأن قراءة الـ memory بتحصل خلال الدورة نفسها مش قبل بدايتها. فإجباري التعليمة اللي بعد `LW` تستنى دورة واحدة لحد ما القيمة توصل `WB` وتُforward من هناك.

- التكلفة: **دورة واحدة** لكل زوج `LW → مستخدم` بالشكل ده.
- مثال `load_use.asm`: `ADD` (I3) قعد في ID دورتين (c5 فيها `ID*` و c6 `ID`) — عشان كده المشروع 9 cycles مش 8.
- مثال `directives.asm` فيه `NOP` بين الـ `LW` و`ADD` فمفيش stall خالص (8 cycles).

**صورته في الرسمة:**

```text
I2 (LW)   EX   MEM  WB
I3 (ADD)  ID*  ID   EX   MEM  WB
```

### 3.3 الحالة 2: Forwarding مقفول (Data Hazard — Costs 2 cycles لكل اعتماد)

لو قفلت switch **Forwarding**، مفيش أي forwarding خالص. أي تعليمة في ID بتقرأ register كتبته تعليمة لسه في **EX** أو **MEM** لازم تستنى.

- **إيه اللي بيحصل:** التعليمة تفضل في ID **3 دورات** (`ID*`, `ID*`, `ID`) — يعني دورتين زيادة لكل اعتماد. السبب إنها لازم تستنى لحد ما المنتج يوصل `WB`، لأن القاعدة: `WB` بيكتب الأول، وبعدين `ID` يقرأ في نفس الدورة. لو المنتج لسه في `EX` أو `MEM` يبقى قيمته مش مكتوبة في الـ RegisterFile لسه.
- في الرسمة: خانتين `ID*` ورا بعض وبعدهم `ID` عادية. والتعليمة اللي وراها في الـ IF بتقعد في IF نفس المدة كمان (لأن الـ IF مجمّد).
- **النتيجة فضل صح**، بس عدد الـ cycles والـ stalls بيزيدوا.
- **أمثلة بالأرقام:**
  - `basic.asm` (3 تعليمات): 7 cycles، 0 stalls، 2 forwards → مع Forwarding مقفول: **9 cycles، 2 stalls، 0 forwards**، ونفس النتيجة `R3 = 30`. (3 + 4 + 2 = 9)
  - `load_use.asm`: 9 cycles، 1 stall → مع Forwarding مقفول: **12 cycles، 4 stalls**، ونفس النتيجة `R1 = R2 = R3 = 40`. فيه اعتمادان: `ADDI→SW` (على R1) و`LW→ADD` (على R2)، كل واحد كلف دورتين.
- **مثال مفصّل** لبرنامج `ADDI R1, R0, 5` / `ADD R2, R1, R1` / `ADD R3, R2, R2` مع Forwarding مقفول: **11 cycles، 4 stalls، 0 forwards**:

```text
cycle:   1    2    3     4     5    6     7     8    9    10   11
I0      IF   ID   EX    MEM   WB
I1            IF   ID*   ID*   ID   EX    MEM   WB
I2                 IF    IF    IF   ID*   ID*   ID   EX   MEM  WB
```

- ملاحظة صغيرة: في cycle 5، الـ WB كتب `R1 = 5` قبل ما الـ ID يقرأ، فالـ `ADD` في c6 دخل EX بالقيمة الصح.

### 3.4 الحالة 3: Load-Use Stall مقفول (مفيش stall — بس النتيجة غلط)

لو قفلت **Load-use stall** (والـ Forwarding لسه شغال): مفيش وقفة خالص، و`LW` في `MEM` مش بيتعمله forwarding.

- **إيه اللي بيحصل:** التعليمة اللي بعد `LW` بتاخد القيمة القديمة اللي قرأتها في ID (قبل ما `LW` يجيب القيمة الجديدة). البرنامج بيخلص أسرع بدورة واحدة، لكن الناتج غلط.
- **مثال:** `load_use.asm` → **8 cycles، 0 stalls**، لكن `R3 = 0` بدل `40` (لأن `R2` اتقرأ 0 في ID قبل ما `LW` يكتب 40).
- في الرسمة: مفيش `ID*` خالص، والـ `ADD` يدخل EX على طول بعد `LW`.

### 3.5 الحالة 4: Branch Taken (خسارة دورتين — مش تكرار stage)

الـ branch بيتحسم في **EX**. لحد ما يوصل EX، الـ pipeline يكون جلب التعليمتين اللي بعده (اللي في `ID` واللي في `IF`).

- **لو مش taken:** مفيش أي خسارة، الـ pipeline يكمّل عادي.
- **لو taken:** التعليمتان اللي في `ID` و`IF` بيكونوا غلط، فبيتـ **flush** (يتلغوا)، و`pc` يروح للـ target، والـ target يتجلب في الدورة اللي بعدها.
- **التكلفة: دورتين** لكل branch taken، مهما كان الـ target بعيد.
- في الرسمة: الصفوف بتاعة التعليمات الملغية يبقى فيها `—` في دورة الـ branch (مش بتظهر في ID/EX/... في الدورة دي)، وبعدها الـ target بيظهر في `IF`.
- **مثال** `branches.asm` (loop بيعد 5 مرات): `BNE` taken 4 مرات (والمرة الخامسة not taken) → 18 تعليمة اتنفذت + 4 fill + 2 × 4 flush = **30 cycles**، `R2 = R3 = 15`.
- الـ branch مش محتاج load-use stall أبدًا، والـ operands بتاعته بتاخد forwarding زي أي تعليمة ALU.

**مثال صغير لـ branch taken** (`ADDI R1, R0, 5` / `BNE R1, R0, 2` / `ADDI R3, R0, 1` / `ADDI R4, R0, 2`) — 10 cycles:

```text
cycle:   1    2    3    4                     5    6    7    8    9    10
I0      IF   ID   EX   MEM                   WB
I1            IF   ID   EX (taken→2)          MEM  WB
I2                 IF   — (flushed)           IF   ID   EX   MEM  WB
I3                      IF (flushed)          —    IF   ID   EX   MEM  WB
```

- في c4 الـ `BNE` في EX: الشرط صح (5 ≠ 0) → الـ `ID` (I2) والـ `IF` (I3) اتلغوا، و`pc` رجع لـ 2. في c5 الـ target (I2) اتجلب من جديد.

### 3.6 حالات مش بتسبب زيادة

- `LW R0, ...`: مفيش stall حتى لو اللي بعده بيقرأ `R0`، لأن `R0` ثابت 0 ومش بيتعمله forwarding.
- المنتج اللي في `WB` وقت ما المستهلك في `ID`: مفيش stall، لأن `WB` بيكتب قبل `ID` يقرأ في نفس الـ cycle.
- المنتج اللي قبل المستهلك بـ 3 تعليمات أو أكتر: مفيش stall حتى مع Forwarding مقفول.
- `NOP`: مش بيوقف حاجة، بس بيمشي 5 cycles زيه زي أي تعليمة.

### 3.7 جدول تلخيصي

| الحالة | الشرط | عدد الـ cycles الزيادة | شكلها في الرسمة | النتيجة |
|---|---|---|---|---|
| Load-use stall (افتراضي) | `LW` في EX + التعليمة في ID تقرأ نفس `rd` (≠ R0) | +1 | `ID*` ثم `ID` | صح |
| Forwarding مقفول | المستهلك في ID بيقرأ register من تعليمة في EX أو MEM | +2 لكل اعتماد | `ID*`, `ID*`, `ID` (+ IF متجمّد) | صح |
| Load-use stall مقفول | نفس شرط load-use لكن الـ stall مقفول | 0 | مفيش `ID*` | غلط (قيمة قديمة) |
| Branch taken | الفرع اتحقق في EX | +2 (flush) | `—` للتعليمات الملغية | صح |
| Branch not taken | الفرع مش متحقق | 0 | عادي | صح |

**الصيغة الكلية:** `total_cycles = executed + 4 + stalls + 2 × taken`

---

## 4. الـ Registers (اللي تحت في الصفحة)

- **العدد والحجم:** 32 register، من `R0` لـ `R31`، كل واحد 32-bit (two's complement من `-2,147,483,648` لـ `2,147,483,647`). أي نتيجة بره المدى بتتلّف (wrap) لـ 32-bit.
- **البداية:** كلهم 0 قبل أول cycle.
- **`R0`:** ثابت دايمًا على 0. لو تعليمة كتبت فيه، الكتابة بتتجاهل (`ADDI R0, R0, 5` مش بتغيّر `R0`). مش بيتعمله forwarding أبدًا، وفي الـ viewer عليه تاج `const` ولونه مختلف.
- **القراءة (ID):** بيقرأ قيم `rs1`/`rs2` (أو الـ base register في `LW`/`SW`) **بعد** ما `WB` يكتب في نفس الدورة.
- **الكتابة (WB):** أي تعليمة بتكتب register (`ADD, SUB, AND, OR, XOR, ADDI, XORI, SLL, SRL, SRA, LW`) بتكتب الناتج في `rd` في stage الـ WB، ولو `rd = R0` بتتجاهل.
- **الـ Forwarding:** القيمة ممكن تروح مباشرة لـ EX قبل ما تتكتب في الـ RegisterFile:
  - من `MEM` (نتيجة ALU لتعليمة مش `LW`) — الأولوية الأولى.
  - من `WB` (القيمة النهائية، بما فيها ناتج `LW`).
- **الـ Viewer:**
  - بيعرض كل الـ 32 register في grid، بالقيمة في الـ cycle المختار.
  - أي register اتغير عن الـ cycle اللي قبله عليه علامة **`Δ`** (زي `R3` في c9 من `load_use.asm` لما `ADD` كتب 40).
  - الـ `R0` عليه `const` دايمًا.
  - لو اخترت cycle 1، مفيش `Δ` لأن دي أول snapshot.
  - الصورة: `screenshots/registers.png` (عند c9 في `load_use.asm`: `R1 = R2 = R3 = 40`).

![Registers at cycle 9](screenshots/registers.png)

---

## 5. الـ Data Memory (اللي تحت في الصفحة)

- **الحجم:** 1024 كلمة (word) بمساحة 4096 بايت، العناوين الصالحة **0 … 4092** بخطوة **4** (لازم العنوان يتقسم على 4). أي عنوان غير متقسم على 4 أو بره المدى بيوقف المحاكاة بخطأ `simulation` مع رقم السطر (مش بيتجاهل).
- **التخزين sparse (مش كل العناوين متعبّرة):** الـ memory بتبدأ فاضية؛ أي عنوان لسه متكتبش فيه قيمته 0. عشان كده الجدول تحت بيعرض **العناوين المتكتبة بس**، مرتّبة رقميًا (0, 4, 8, ...).
- **القيم الأولية من `.data`:** أوامر `.word` بتتكتب في الـ memory **قبل cycle 1**، فبتظهر من أول snapshot وكل التعليمات بتشوفها. مثال `directives.asm`: memory فيها `{0: 10, 4: 20}` قبل أول دورة.
- **`SW` (store):** في stage الـ MEM بيكتب قيمة `rs2` في العنوان `base + offset` (اللي اتحسب في EX). بيخزّن أقل 32-bit.
- **`LW` (load):** في stage الـ MEM بيقرأ الـ word من العنوان `base + offset`، والـ WB بيكتبه في `rd`. القيمة المقروءة بتتعامل كـ 32-bit two's complement (sign-extended).
- **العنوان:** `wrap32(base + offset)`؛ الـ offset ممكن يكون رقم من `-32768` لـ `32767` أو label من `.data` (بيتحوّل لعنوان البايت بتاع أول كلمة بعد الـ label).
- **الـ Viewer:**
  - جدول فيه عمودين: **Address** و **Value**، للعناوين المتكتبة فقط في الـ cycle المختار.
  - العنوان اللي اتكتب أو اتغير في الـ cycle ده عليه شارة **`updated`** (زي العنوان 0 في c5 من `load_use.asm` بعد ما `SW` كتب 40).
  - لو مفيش حاجة اتكتبت لسه: رسالة "No memory addresses have been written yet. Unwritten words read as 0."
  - الصورة: `screenshots/memory.png` (عند c5: العنوان `0` قيمته `40` وعليه `updated`).

![Data memory at cycle 5](screenshots/memory.png)

> في `load_use.asm` الـ `SW` بتكتب في c5 (stage MEM)، فالذاكرة عند c5 بقت `{0: 40}`، والـ `LW` بتقرأها في c6.

---

## 6. الـ Operations المتاحة (17 تعليمة)

الـ mnemonics مش حساسة لحالة الحروف (`add` = `ADD`)، والتعليقات بـ `#` أو `;`، والبرنامج أقصى حاجة **200 تعليمة**.

### 6.1 حساب ومنطق بين registers

| Mnemonic | الصيغة | العملية |
|---|---|---|
| `ADD` | `ADD rd, rs1, rs2` | `rd ← rs1 + rs2` |
| `SUB` | `SUB rd, rs1, rs2` | `rd ← rs1 - rs2` |
| `AND` | `AND rd, rs1, rs2` | `rd ← rs1 & rs2` |
| `OR` | `OR rd, rs1, rs2` | `rd ← rs1 \| rs2` |
| `XOR` | `XOR rd, rs1, rs2` | `rd ← rs1 ^ rs2` |

### 6.2 حساب مع قيمة فورية (immediate)

| Mnemonic | الصيغة | العملية |
|---|---|---|
| `ADDI` | `ADDI rd, rs1, imm` | `rd ← rs1 + imm` (الـ imm من `-32768` لـ `32767`) |
| `XORI` | `XORI rd, rs1, imm` | `rd ← rs1 ^ imm` |

### 6.3 إزاحة (shifts)

| Mnemonic | الصيغة | العملية |
|---|---|---|
| `SLL` | `SLL rd, rs1, shamt` | إزاحة لليسار، مع لف 32-bit |
| `SRL` | `SRL rd, rs1, shamt` | إزاحة لليمين على أساس unsigned 32-bit |
| `SRA` | `SRA rd, rs1, shamt` | إزاحة حسابية لليمين (بتحافظ على علامة الرقم) |

`shamt` لازم يكون من `0` لـ `31`.

### 6.4 ذاكرة (memory)

| Mnemonic | الصيغة | العملية |
|---|---|---|
| `LW` | `LW rd, off(base)` | `rd ← mem[base + off]` |
| `SW` | `SW rs2, off(base)` | `mem[base + off] ← rs2` |

### 6.5 فروع (branches) — القفز مطلق (absolute) مش نسبي

| Mnemonic | الصيغة | العملية |
|---|---|---|
| `BEQ` | `BEQ rs1, rs2, target` | يقفز لو `rs1 == rs2` |
| `BNE` | `BNE rs1, rs2, target` | يقفز لو `rs1 != rs2` |
| `BLT` | `BLT rs1, rs2, target` | يقفز لو `rs1 < rs2` (مقارنة بإشارة) |
| `BGE` | `BGE rs1, rs2, target` | يقفز لو `rs1 >= rs2` (مقارنة بإشارة) |

- `target` يا اسم label (زي `loop`) يا رقم تعليمة من 0 (`2` يعني `I2`)، أو `instruction_count` (خروج من البرنامج).
- الأمثلة والـ labels في `.text` مش بتتحسب من الـ 200 تعليمة.

### 6.6 بدون عملية

| Mnemonic | الصيغة | العملية |
|---|---|---|
| `NOP` | `NOP` | مفيش عملية، لكن بياخد 5 cycles في الـ pipeline |

### 6.7 Directives (مش تعليمات لكن جزء من الكود)

| Directive | المكان | المعنى |
|---|---|---|
| `.text` | أي مكان | يختار قسم التعليمات (وهو الافتراضي) |
| `.data` | أي مكان | يختار قسم البيانات |
| `.word v1, v2, ...` | جوه `.data` بس | يكتب القيم في الـ memory قبل cycle 1 (كل قيمة في word، والعنوان بيزيد 4) |

---

## 7. الـ Operations اللي اتضافت ومكانتش موجودة في الـ repo الأصلي

الـ repo الأصلي (`origin/main`) كان فيه **8 تعليمات بس**:

`ADD`, `SUB`, `AND`, `OR`, `ADDI`, `LW`, `SW`, `NOP`

النسخة الحالية فيها **17 تعليمة**. الـ **9 عمليات الجديدة** اللي مكانتش موجودة في الأصل هي:

| العملية الجديدة | الصيغة | بتعمل إيه | ملاحظة |
|---|---|---|---|
| `XOR` | `XOR rd, rs1, rs2` | XOR بين registerين | عملية منطقية |
| `XORI` | `XORI rd, rs1, imm` | XOR بين register وimm | — |
| `SLL` | `SLL rd, rs1, shamt` | إزاحة لليسار | shamt 0..31 |
| `SRL` | `SRL rd, rs1, shamt` | إزاحة لليمين (unsigned) | shamt 0..31 |
| `SRA` | `SRA rd, rs1, shamt` | إزاحة لليمين (arithmetic) | بتحافظ على الإشارة |
| `BEQ` | `BEQ rs1, rs2, target` | فرع لو متساويين | محتاج labels/targets |
| `BNE` | `BNE rs1, rs2, target` | فرع لو مش متساويين | — |
| `BLT` | `BLT rs1, rs2, target` | فرع لو الأول أصغر (signed) | — |
| `BGE` | `BGE rs1, rs2, target` | فرع لو الأول أكبر أو يساوي (signed) | — |

**إضافات تانية مرتبطة (مش تعليمات جديدة):**

- **Labels و branch targets** (عشان تعرف تقفز في الـ branches، وممكن تستخدم labels البيانات كـ offset).
- **Directives** `.text`, `.data`, `.word` — عشان تحجز قيم ابتدائية في الـ memory قبل التشغيل (مثال `directives.asm`).
- **Pipeline switches:** `Forwarding` و `Load-use stall` في الواجهة والـ API.
- **"Why this cycle?"**: كارت شرح الـ cycle المختار، والـ API رجّع `branch` و `flushed` عشان يدعمه.
- **دعم الـ AI Compiler** للـ XOR والـ shifts والـ branches وwhile loops.

**منين تتأكد بنفسك؟**

- `git diff origin/main..HEAD -- backend/app/core/instruction.py docs/isa-spec.md` — هيوريك الـ opcodes اللي اتضافت.
- الـ commits اللي ضافت الـ ISA الجديدة: `f2f9014` (conditional branches + labels) و `dd8d3fa` (XOR + shifts + directives)، والاتنين جايين من branch `feat/isa-alu-shifts` (merge في `bfcc5ca`). بعديهم commits محلية (`0f5686f` للـ AI، `91d2180` للـ pipeline switches + الشرح).
- `backend/tests/test_alu.py`, `test_parser.py`, `test_control_unit.py`, `test_cycle_engine.py` فيها اختبارات للعمليات الجديدة.

---

## 8. حدود وأخطاء لازم تعرفها

| الحد | القيمة |
|---|---|
| أقصى عدد تعليمات في البرنامج | 200 تعليمة |
| Immediate | `-32768` … `32767` |
| Shift amount | `0` … `31` |
| قيم `.word` | `-2147483648` … `4294967295` (أقصى 1024 كلمة) |
| عناوين الـ Data Memory | `0` … `4092` بخطوة 4 |
| أقصى عدد cycles قبل التوقف | 1000 (بعدها خطأ `Simulation did not finish within 1000 cycles` — بيحمي من الـ infinite loops) |
| حجم ملف `.asm` المرفوع | 100 KB |
| حجم جسم طلب `/api/simulate` | 100,000 حرف |

- **أخطاء الـ parse** (`type: "parse"`): بتترجع كلها مرة واحدة مع أرقام السطور، ومفيش محاكاة.
- **أخطاء الـ simulation** (`type: "simulation"`): عنوان memory مش متقسم على 4، عنوان بره المدى، أو عدّى 1000 cycle.
- **أخطاء الطلب** (`type: "request"`): الملف مش `.asm` (400)، أكبر من 100 KB (413)، مش UTF-8 صالح (400)، أو السيرفر مش متاح.

---

## 9. ملخص سريع في 6 سطور

1. تكتب Assembly → الـ Frontend يبعته لـ `/api/simulate`.
2. الـ Parser يحوّل النص لتعليمات (أو يرجع كل الأخطاء) وبيجهّز قيم `.word` في الـ memory.
3. الـ CycleEngine يعمل loop على cycles؛ كل تعليمة تمشي `IF → ID → EX → MEM → WB`.
4. في الحالات العادية كل تعليمة 5 cycles؛ الزيادة بتحصل بسبب: **load-use stall** (دورة زيادة في ID)، **forwarding مقفول** (دورتين زيادة لكل اعتماد)، أو **branch taken** (دورتين ضايعين في الـ flush).
5. الـ Registers (32، و`R0` ثابت 0) والـ Memory (كلمات متباعدة على 0..4092) بيتسجلوا في snapshot لكل cycle، والواجهة تعرض الـ cycle اللي تختاره مع شرح "Why this cycle?".
6. عدد الـ cycles النهائي: `executed + 4 + stalls + 2 × taken`.
