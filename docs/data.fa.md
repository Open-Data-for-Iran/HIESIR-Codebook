# فایل‌های داده

هر فایل کجاست، هر ستون چه معنایی دارد، و چگونه فایل‌ها را بدون از دست دادن صفر ابتدای کدها بخوانید.

برای آشنایی با کلیدهای سالانه، اصلاح کدهای خام و نمونهٔ ادغام، [مفاهیم راهنمای کدها](concepts.md) را بخوانید.

!!! tip "فقط دنبال یک قلم هستید؟"
    [جست‌وجوی اقلام](explorer.md) بیشتر پرسش‌ها را بدون باز کردن هیچ CSV پاسخ می‌دهد.

## شروع سریع {#quick-start}

از ریشهٔ مخزن، پوشهٔ نتایج را باز کنید یا مسیر پوشهٔ بستهٔ استخراج‌شدهٔ
نسخهٔ `0.3.x`، `0.4.x` یا `0.5.x` را بدهید که `datapackage.json` در آن است. فقط فایل‌های محلی خوانده می‌شوند.

```python
from hiesir_codebook import Codebook

cb = Codebook(path="output/5_results")
print(cb.years)
print(cb.version)
print(cb.tables.items.head())
print(cb.classification(year=1403).categories_for("011111"))
```

در نتایج محلی بدون فایل مشخصات انتشار، مقدار `cb.version` برابر `None` است.
جدول‌های `cb.tables` با Polars خوانده می‌شوند و صفر ابتدای کدها حفظ می‌شود.
`cb.years` سال‌های تحت پوشش و `cb.tables.years` وضعیت همهٔ سال‌ها را نشان می‌دهد.
با اجرای `cb.register(combined)` در [نمونهٔ پوشاک](classifications.md)
می‌توانید طبقه‌بندی سالانه را به همین نمونه اضافه کنید و با
`cb.classification("my_expenditure", year=1403)` آن را بخوانید.
ثبت دوبارهٔ یک نام در همان سال خطای `ValueError` می‌دهد.

### خواندن فایل‌های جداگانه با pandas

```python
import pandas as pd

TEXT = {"code": str, "sub": str, "expenditure_code": str}
q = pd.read_csv("output/2_corrected/questionnaire_1403.csv", dtype=TEXT)
items = q[q.kind == "item"]

series = pd.read_csv("output/3_items/series.csv", dtype={"expenditure_code": str})  # code, label, recall
changes = pd.read_csv("output/3_items/changes.csv")  # 1 -> 1 changes, merges, splits

# or the results: one table per thing, with English labels
crosswalk = pd.read_csv(
    "output/5_results/items.csv", dtype={"expenditure_code": str, "code": str, "sub": str}
)

# join with the raw data, which stores codes as numbers
items = items.assign(Commodity_Code=items.expenditure_code.astype(int))
```

همین فایل‌ها را می‌توانید از این سایت دریافت کنید:
[2_corrected/questionnaire_1403.csv](2_corrected/questionnaire_1403.csv) (هر سال دیگری را به جای ۱۴۰۳ بگذارید)،
[3_items/series.csv](3_items/series.csv)، [3_items/changes.csv](3_items/changes.csv)،
[4_groups/groups.csv](4_groups/groups.csv)، [4_groups/members.csv](4_groups/members.csv)، [4_groups/changes.csv](4_groups/changes.csv) و [4_groups/header_changes.csv](4_groups/header_changes.csv)؛ نتیجه‌ها: [5_results/years.csv](5_results/years.csv)، [5_results/pdfs.csv](5_results/pdfs.csv)، [5_results/sections.csv](5_results/sections.csv)، [5_results/headers.csv](5_results/headers.csv)، [5_results/items.csv](5_results/items.csv)، [5_results/series.csv](5_results/series.csv)، [5_results/groups.csv](5_results/groups.csv)، [5_results/changes.csv](5_results/changes.csv)، [5_results/change_series.csv](5_results/change_series.csv)، [5_results/group_changes.csv](5_results/group_changes.csv)، [5_results/group_header_changes.csv](5_results/group_header_changes.csv)، [5_results/code_corrections.csv](5_results/code_corrections.csv) و [5_results/code_usage.csv](5_results/code_usage.csv).

| فایل | هر سطر یعنی | جزئیات |
|---|---|---|
| `2_corrected/questionnaire_<year>.csv` | یک بخش، سرگروه یا قلمِ پرسشنامه آن سال | [ستون‌ها](#csv-columns) |
| `2_corrected/autocorrect/canonical.csv` | عبارتی که به چند شکل چاپ شده، با نوشتاری که گروهش می‌گیرد و دلیل آن | [اصلاحات](methods/corrections.md) |
| `2_corrected/autocorrect/words.csv` | واژه‌ای که به‌طور خودکار اصلاح شده: آموخته از گروه‌های عبارت‌ها، یکی‌شده (ی، ک، همزه)، یک شکل برای واژه‌ای که یک قلم به دو شکل چاپ کرده، یا یافته با فهرست واژه‌های hazm، با نوع، شمار کاربرد و شاهد آن | [اصلاحات](methods/corrections.md) |
| `3_items/series.csv` | یک سری: یک کد با یک عبارت و یک دوره یادآوری (`recall_period`)، تا زمانی که هر سه ثابت بمانند | [مرحله ۱](methods/items.md#stage-1-series) |
| `3_items/changes.csv` | یک تغییر میان سری‌ها: تغییر عبارت، تغییر کد یا تغییر دوره یادآوری (۱ ← ۱)، یا ادغام، تفکیک یا بازگروه‌بندی میان مجموعه‌هایی از سری‌ها؛ هر تغییر سری‌های پیش از خود را پایان می‌دهد و سری‌های پس از خود را آغاز می‌کند | [مرحله ۲](methods/items.md#stage-2-changes) |
| `3_items/suggested/changes.csv` | تغییری که برنامه پیدا کرده، همان‌گونه که پیدا کرده: بی شناسه، تصمیم یا یادداشت | [پیشنهادها و تصمیم‌ها](methods/items.md#who-decides) |
| `4_groups/groups.csv` | یک گروه: یک سرگروه با کد و عنوانش، تا زمانی که سری‌های زیر آن همان بمانند؛ `printed` برابر false جایی که پرسشنامه آن را چاپ نمی‌کند و از پیشوند اقلامش ساخته شده | [سرگروه‌ها](methods/groups.md) |
| `4_groups/members.csv` | یک قلم در یک سال: گروه آن در سطح ۲، ۳ و ۴ | [سرگروه‌ها](methods/groups.md) |
| `4_groups/changes.csv` | یک تغییر محتوا: دو گروهی که اقلامی میانشان ادامه یافته (ادامه، تفکیک، ادغام، بازگروه‌بندی)، با `score` که می‌گوید چه‌قدر سازگارند؛ برنامه پیدایش می‌کند | [تغییر محتوا](methods/groups.md#content-changes) |
| `4_groups/header_changes.csv` | یک تغییر سرگروه که curated/ بیان می‌کند: تغییر عنوان یا تغییر کد | [تغییر سرگروه](methods/groups.md#header-changes) |
| `4_groups/suggested/header_changes.csv` | تغییر سرگروهی که برنامه پیدا کرده، همان‌گونه که پیدا کرده: بی شناسه، تصمیم یا یادداشت | [تغییر سرگروه](methods/groups.md#header-changes) |
| `5_results/items.csv` | یک قلم در یک سال: عبارت فارسی (یکدست‌شده، و چاپی و منظور) و انگلیسی، سری، گروه در سطح ۲، ۳ و ۴، و جای چاپ آن: جدول پیوند با داده‌های خانوار | [نتیجه‌ها](#results) |
| `5_results/series.csv`، `groups.csv` | یک سری یا گروه، با `label_fa` و `label_en`؛ سری همراه با تغییرهایی که آغازش کرده و پایانش داده‌اند (`starts`، `ends`) | [نتیجه‌ها](#results) |
| `5_results/changes.csv`، `group_changes.csv`، `group_header_changes.csv` | یک تغییر میان سری‌ها، در محتوای گروه‌ها یا در سرگروه، مانند `3_items/` و `4_groups/`، با ستون‌های متنی `from_label_fa` / `to_label_fa` | [نتیجه‌ها](#results) |
| `5_results/change_series.csv` | سری‌ای در یک سوی یک تغییر: `from_series` / `to_series` به شکل بلند | [نتیجه‌ها](#results) |
| `5_results/group_header_change_groups.csv` | گروهی در یک سوی یک تغییر سرگروه: `from_group` / `to_group` به شکل بلند | [نتیجه‌ها](#results) |
| `4_groups/header_change_flows.csv`، `5_results/group_header_change_flows.csv` | چه چیزی در یک تغییر سرگروه کجا رفت: یک تغییر گروه، با نوع moved، split_off، merged_in یا part بنا بر این‌که چه سهمی از هر گروه است | [چه چیزی کجا رفت](methods/groups.md#what-went-where) |
| `5_results/years.csv` | یک سال از ۱۳۶۳ تا ۱۴۰۳: `covered`، `old_code_scheme` (۱۳۸۲)، `scan_only` یا `no_pdf`، با شمار PDFها و اقلامش، و یادداشتی درباره وضعیتش به انگلیسی و فارسی (`note_en`، `note_fa`) | [نتیجه‌ها](#results) |
| `5_results/pdfs.csv` | یک PDF پرسشنامه: `data/pdfs.csv` با نشانی دریافت آن (`url`) | [نتیجه‌ها](#results) |
| `5_results/sections.csv`، `headers.csv` | یک بخش یا سرگروه، همان‌گونه که آن سال چاپ شده؛ بخش با `label_en` و دوره یادآوری‌اش (`recall_period`: `month`، `12_months`)، سرگروه با `group_id` آن؛ جایی که چیزی چاپ نشده `page` و کادر خالی است (بخش ۲ سال ۱۳۸۳: صفحه ۱۴ آن PDF سفید است و بخش از ۱۳۸۴ رونویسی شده)؛ بخش، جایی که نکته‌ای هست، با یادداشتی به انگلیسی و فارسی (`note_en`، `note_fa`) از `curated/5_results/section_notes.csv` | [نتیجه‌ها](#results) |
| `5_results/alerts.csv`، `alert_series.csv` | هشدار: آن‌چه پیش از مقایسه سری‌ها در گذر از یک سال باید دانست، وقتی متن پرسشنامه آن را نشان نمی‌دهد، به انگلیسی و فارسی؛ `alert_series.csv` سری‌هایش را نام می‌برد و `series.csv` هشدارهای هر سری را (`alerts`). اول این‌ها را بخوانید: `A0001`، حق‌الزحمه جراحی 063147 و 063148 که از ۱۳۹۷ با صورت‌حساب بیمارستان گزارش می‌شود | [نتیجه‌ها](#results) |
| `5_results/bundles.csv`، `bundle_series.csv`، `bundle_years.csv` | مجموعه‌هایی از سری‌ها که جمعشان در همه سال‌هایشان هم‌سنج است: سطح ۱ از میان تغییر عبارت، کد و دوره یادآوری هر سال یک کد را دنبال می‌کند؛ سطح بالاتر دسته‌هایی را که ادغام، تفکیک یا بازگروه‌بندی به هم پیوسته جمع می‌زند (`parent`، `level`، `width`، `first_year`، `last_year`، `year`، `changes`، `series`). `bundle_series.csv` سری‌های هر دسته را فهرست می‌کند، `bundle_years.csv` سری‌ها و `codes` هر سال را که باید جمع زد | [دسته‌ها](methods/items.md#bundles) |
| `5_results/code_corrections.csv`، `code_usage.csv` | `curated/data/code_corrections.csv` و `data/code_usage.csv`، با کد داده خام به نام `raw_code` و `occurrence` به نام `households` | [نتیجه‌ها](#results) |

فایل‌های `changes.csv` بیرون از `suggested/` نتیجه‌اند: هر سطرشان را سطری در
`curated/` تأیید، اصلاح یا افزوده، با `decision` و `note` آن. برنامه خودش درباره
چیزی تصمیم نمی‌گیرد؛ پیشنهادهایش در `suggested/` هستند، بی شناسه و تصمیم.

## نتیجه‌ها {#results}

از نسخهٔ `0.5.0` داده‌ها، اصلاحات ساختاری پرسشنامه و دلیل آن‌ها در
`questionnaire_corrections.csv` ثبت می‌شوند. با `item.source.corrections`
می‌توانید آن‌ها را ببینید. بسته‌های قدیمی این فایل را ندارند و حتی اگر
اصلاحی انجام شده باشد، یک تاپل خالی برمی‌گردانند.

`output/5_results/` آنچه کاربر دفترچه کد لازم دارد را در یک پوشه تخت جمع
می‌کند، بی‌آن‌که لازم باشد مرحله‌ها را بشناسد. در آن هیچ تصمیم تازه‌ای گرفته
نمی‌شود: `2_corrected/`، `3_items/` و `4_groups/` را با برچسب‌های انگلیسی
پیوند می‌دهد که دستی نگه داشته می‌شوند: `curated/2_corrected/labels_en.csv` (یکی برای هر عبارت بخش)،
`curated/3_items/labels_en.csv` (یکی
برای هر سری) و `curated/4_groups/labels_en.csv` (یکی برای هر عبارت سرگروه). هر
ستون متنی `label_fa` یا `label_en` است.

برچسب‌های انگلیسی هرجا که با فارسی جور باشند واژه‌هایشان را از عنوان‌های
انگلیسی COICOP گرفته‌اند؛ طبقه‌بندی COICOP نیستند. واژه‌ای که نام انگلیسی
درستی ندارد با حروف انگلیسی نوشته می‌شود (`Charghad`، `Kalbas`). در هر فایل
برچسب، ستون `note` می‌گوید چه بررسی شده و ستون `source` کجا.

ساخت بررسی می‌کند که هر قلم یک سری و یک گروه داشته باشد، و هر سری و گروه
برچسب انگلیسی داشته باشد و هیچ برچسبی به سری یا گروهی که دیگر نیست اشاره
نکند.

همین فایل‌ها، بدون BOM، به شکل یک بسته داده منتشر می‌شوند: یک فایل zip با
`datapackage.json` که نوع، معنی و مقدارهای مجاز هر ستون و کلیدهای میان
فایل‌ها را می‌گوید. `uv run hiesir-codebook package` آن را در `dist/package/`
می‌سازد و با طرح خودش بررسی می‌کند؛ برچسب انتشارش `data-v<version>` است.
نسخه patch داده را اصلاح می‌کند، نسخه minor سال، تغییر، ستون یا فایل تازه
می‌افزاید، و نسخه major ستونی را تغییر نام می‌دهد یا برمی‌دارد.

## پوشه‌ها {#folders}

| پوشه | محتوا | در git | ویرایش توسط |
|---|---|---|---|
| `data/` | ورودی‌های بیرونی: فایل‌های PDF و جدول تعداد خانوارهای گزارش‌دهنده هر کد | جدول تعداد خانوار و `pdfs.csv` (PDFها در یک انتشار GitHub‌اند) | هیچ‌کس (فقط جایگزین می‌شود) |
| `curated/` | تصمیم‌های دستی: `2_corrected/` (`misreads.csv`: جاهایی که خواننده PDF صفحه را نادرست خوانده؛ `corrections.csv`: اصلاح اقلام و سرگروه‌ها؛ `typos.csv` و `writing.csv`: اصلاح دستی خطاهای چاپی و شیوه نوشتن واژه‌ها؛ `labels.csv`: تصمیم‌های سطری درباره عبارت‌ها؛ `wordings.csv`: یک نوشتار برای یک قلم؛ `words.csv`: واژه‌هایی که hazm ندارد؛ `header_exceptions.csv`؛ `labels_en.csv`: برچسب انگلیسی بخش‌ها)، `3_items/` (`changes.csv`؛ `labels_en.csv`: برچسب انگلیسی سری‌ها)، `4_groups/` (`changes.csv`؛ `labels_en.csv`: برچسب انگلیسی گروه‌ها): تصمیم‌های پوشه هم‌نام در `output/`؛ `data/` (`code_corrections.csv`): کدهای اشتباه داده خام، برای بعد | بله | افراد |
| `output/` | خروجی همه مراحل: `1_extracted/`، `2_corrected/`، `3_items/`، `4_groups/`، `5_results/` و `metrics.json` (اعداد ساخت، که همین صفحه‌ها نقل می‌کنند) | بله | فقط برنامه |
| `reports/` | کمک‌های بازبینی: `change_evidence.csv` (تعداد خانوارهای پشت هر تغییر) و `code_reuse.csv` (کدهایی که برای قلم دیگری به کار رفته‌اند) | خیر | فقط برنامه |

## ستون‌های CSV {#csv-columns}

| ستون | معنی |
|---|---|
| `section` | شماره بخش |
| `kind` | `section` (بخش)، `header` (سطر سرگروه) یا `item` (قلم) |
| `level` | ۲ تا ۴ برای سرگروه‌ها، ۵ برای اقلام |
| `code` | کد به شکل چاپی، یکسان‌سازی‌شده: `0111`، `091 A`، `01111, 01112` |
| `sub` | کد فرعی دورقمی قلم |
| `expenditure_code` | کد کامل قلم: رقم‌های `code` و سپس `sub` (`0111` + `11` ← `011111`)؛ برای بخش‌ها و سرگروه‌ها خالی |
| `description` | شرح قلم، یا عنوان کامل بخش در سطرهای بخش؛ در `2_corrected/` شرح یکدست‌شده: هیچ دو شرحی فقط در شیوه نوشتن تفاوت ندارند |
| `printed` | در `2_corrected/` و `5_results/items.csv`: شرح همان‌طور که در PDF چاپ شده: مانند `1_extracted/`، با اصلاح خوانش‌های نادرست `curated/2_corrected/misreads.csv`؛ خالی برای سطرهایی که در PDF چاپ نشده‌اند |
| `intended` | در `2_corrected/` و `5_results/items.csv`: شرح همان‌طور که پرسشنامه منظور داشته: `printed` با اصلاح سطرهای `corrections.csv` و غلط‌های تایپی `typos.csv`، هنوز به نوشتار چاپی (فاصله‌گذاری، نشانه‌گذاری و املا همان‌طور که در PDF است)؛ `description` (`label_fa` در `items.csv`) همین شرح یکدست‌شده است |
| `page` | شماره صفحه PDF (از ۱) |
| `top`، `bottom`، `left`، `right` | سطر جدولی که قلم در آن چاپ شده، در همان صفحه، بر حسب پوینت (۱/۷۲ اینچ) از گوشه بالا و چپ صفحه: میان خطوط آن سطر و تا مرزهای بیرونی جدول (جایی که سطر خط ندارد، محدوده سطر کد و سطرهای شکسته شرح)؛ برای سطرهایی که در PDF چاپ نشده‌اند (مثلاً بخشی که از سال دیگر کپی شده) خالی است. جست‌وجوی اقلام با آن‌ها سطر را روی فرم چاپی برجسته می‌کند |

«کد هزینه» هم کالا و هم خدمات را در بر می‌گیرد (اجاره، شهریه، بیمه، انتقالات)،
مطابق ستون «شرح هزینه» پرسشنامه. این همان کدی است که در داده‌های خام
`Commodity_Code` نام دارد.

کدها متن هستند و صفر ابتدایی‌شان حفظ می‌شود (`011111`): گروه‌های اصلی ۰۱ تا ۰۹
طبقه‌بندی COICOP با صفر شروع می‌شوند و این صفر بخشی از کد است. داده‌های خام
کدها را به صورت عدد ذخیره می‌کنند (`11111`)، پس اتصال را با
`int(expenditure_code)` انجام دهید. در pandas با
`dtype={"code": str, "sub": str, "expenditure_code": str}` بخوانید. اگر CSV را
مستقیم در Excel باز کنید صفرها روی صفحه حذف می‌شوند؛ از مسیر
Data → From Text/CSV استفاده کنید و نوع این ستون‌ها را Text بگذارید.

فایل‌ها UTF-8 همراه با BOM هستند تا Excel متن فارسی را درست نشان دهد، و پایان
سطرشان LF است (با `.gitattributes`) تا تفاوت‌ها در هر سیستم‌عاملی تمیز دیده شوند.

## پوشش {#coverage}

«کدهای جاافتاده داده خام» یعنی کدهایی که در داده‌های خام آن سال هستند ولی در
پرسشنامه نیستند، پیش از اصلاحات ← پس از اصلاحات.

| سال‌ها | کدهای جاافتاده داده خام | توضیح |
|---|---|---|
| ۱۳۸۳ | ۷ ← ۱ | صفحه بخش ۲ در PDF خالی است؛ تنها کد باقی‌مانده، `231`، کد قلم نیست |
| ۱۳۸۴ | ۱ ← ۰ | |
| ۱۳۸۵ | ۰ | |
| ۱۳۸۶ | ۹ ← ۰ | غلط‌های تایپی کد در صفحه ۲۷ و جاهای دیگر |
| ۱۳۸۷ تا ۱۳۸۹ | ۰، ۵، ۱ | کدهای باقی‌مانده را هر کدام فقط ۱ یا ۲ خانوار گزارش کرده‌اند |
| ۱۳۹۰ تا ۱۴۰۳ | ۰ | ۱۳۹۵، ۱۳۹۶، ۱۳۹۹ و ۱۴۰۲ از ترمیم قلم (فونت) عبور می‌کنند |
| ۱۳۶۳ تا ۱۳۸۱ | — | فقط تصویر اسکن‌شده؛ نیاز به OCR دارد |

در زمان توسعه، خروجی‌ها با کاربرگ‌های دستی قبلی هم مقایسه شدند: کد اقلام یکسان
بود و ۹۶ تا ۹۹ درصد شرح‌ها برای ۱۳۹۰ تا ۱۴۰۳ یکسان بود. باقی تفاوت‌ها ویرایش‌های
دستی بودند (اصلاح غلط تایپی، رقم فارسی، عبارت‌های بعدی)، نه خطای استخراج.

## فایل‌های ورودی {#input-files}

فایل‌های PDF در git نیستند (`.gitignore` را ببینید؛ انتشار `questionnaires` آن‌ها را نگه می‌دارد،
`data/pdfs.csv` آن‌ها را با حجم و SHA-256 فهرست می‌کند و `hiesir-codebook pdfs download`
آن‌ها را دانلود و بررسی می‌کند) و جدول تعداد خانوار در git است. همه انتظار می‌رود در `data/` باشند:

```
data/
  pdf/questionnaire_<year>[_urban|_rural].pdf
  pdfs.csv
  code_usage.csv
```

جدول تعداد خانوار در قالب بلند است، یک سطر برای هر سال و کد (۱۳۶۳ تا ۱۴۰۳):
`year`، `expenditure_code` (عدد، همان‌طور که داده‌های خام ذخیره می‌کنند: `11111`)،
`occurrence` (تعداد خانوارهایی که آن را گزارش کرده‌اند) و `expenditure_share` (درصد آن از
هزینه‌های آن سال؛ ممکن است خالی باشد). این جدول با hbsir از داده‌های خام ساخته
می‌شود، که نخست هر هزینه را سالانه می‌کند (تقسیم بر دوره یادآوری جدول، ۳۰ یا ۳۶۰
روز، ضرب در ۳۶۰)، پس سهم از هزینه نیازی به تعدیل برای دوره یادآوری ندارد. شمار
خانوارها اما دارد: خانواری شمرده می‌شود که کد را در دوره یادآوری گزارش کرده، پس دوره
بلندتر خانوارهای بیشتری را می‌شمارد.

با `--data <folder>` می‌توانید پوشه دیگری را به برنامه معرفی کنید.
