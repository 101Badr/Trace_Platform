"""
main views: the public face of the platform — landing page (interactive hero, engine demo),
privacy, terms, the design-system showcase — and the platform-wide error pages.
Function-based views only.
"""

from django.http import HttpResponseServerError
from django.shortcuts import render
from django.template import loader
from django.utils import timezone

from reports.models import Report


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------
SECTORS = [
    {"key": "airport", "name": "المطارات", "icon": "plane", "image": "main/images/sectors/airport.webp",
     "text": "ربط بلاغات المسافرين بما يجده موظفو الصالات والبوابات خلال دقائق."},
    {"key": "university", "name": "الجامعات", "icon": "graduation-cap", "image": "main/images/sectors/university.webp",
     "text": "مكتب مفقودات موحد لكل المباني والمكتبات والقاعات."},
    {"key": "hotel", "name": "الفنادق", "icon": "bell-concierge", "image": "main/images/sectors/hotel.webp",
     "text": "توثيق الأمانات من الغرف والمطاعم وتسليمها للنزلاء بثقة."},
    {"key": "hospital", "name": "المستشفيات", "icon": "hospital", "image": "main/images/sectors/hospital.webp",
     "text": "حماية ممتلكات المرضى والزوار مع سجل تسليم موثق."},
    {"key": "mall", "name": "المجمعات التجارية", "icon": "shopping-bag", "image": "main/images/sectors/mall.webp",
     "text": "خدمة عملاء أسرع لمتعلقات المتسوقين المفقودة."},
    {"key": "school", "name": "المدارس", "icon": "school", "image": "main/images/sectors/school.webp",
     "text": "إعادة أغراض الطلاب لأولياء أمورهم بطريقة منظمة."},
    {"key": "transit", "name": "محطات النقل", "icon": "train-front", "image": "main/images/sectors/transit.webp",
     "text": "متابعة ما يُترك في القطارات والحافلات والأرصفة."},
    {"key": "events", "name": "الفعاليات والمعارض", "icon": "ticket", "image": "main/images/sectors/events.webp",
     "text": "نقطة مفقودات مؤقتة وذكية لكل فعالية."},
]

FAQS = [
    ("هل تعتمد المطابقة على الذكاء الاصطناعي؟",
     "لا. يعتمد مفقود على محرك خوارزمي مكتوب بلغة Python يقارن الفئة واللون والموقع والتاريخ والعلامة التجارية والوصف "
     "بأوزان موثقة، ويعرض سبب كل درجة. لا نستخدم نماذج ذكاء اصطناعي خارجية ولا نحلل الصور آلياً."),
    ("هل درجة التطابق تثبت الملكية؟",
     "لا. الدرجة مؤشر تشابه يساعد الموظف على ترتيب الأولويات. الملكية تُعتمد فقط بعد مطالبة يراجعها موظف مخول "
     "ويقارنها بتفاصيل سرية لا يعرفها إلا المالك."),
    ("هل يرى موظفو مؤسسة أخرى بلاغاتنا؟",
     "لا. كل مؤسسة لها مساحة عمل مستقلة، ويتحقق الخادم من عضوية المستخدم في المؤسسة قبل عرض أي سجل أو صورة."),
    ("من يستطيع رؤية التفاصيل السرية للبلاغ؟",
     "صاحب البلاغ والمراجعون المخولون فقط. لا تُعرض للعامة ولا تدخل في حساب درجة التطابق ولا تُسجل في سجل النشاط."),
    ("كيف ينضم المسافر أو الطالب إلى المنصة؟",
     "ينشئ حساباً ثم ينضم إلى المؤسسة برمز الانضمام الذي تعرضه المؤسسة في مكتب المفقودات، فيحصل على دور «عضو» فقط."),
    ("هل يمكن تسليم العنصر مرتين بالخطأ؟",
     "لا. قاعدة البيانات نفسها تمنع تسجيل أكثر من عملية تسليم لنفس العنصر، ويتم التسليم داخل معاملة ذرية واحدة."),
]


def engine_demo():
    """Score two illustrative reports with the REAL matching engine (no hard-coded percentage)."""
    from datetime import timedelta

    from matching.engine.location import Place
    from matching.engine.scoring import ReportFeatures, score_pair

    now = timezone.now()
    lost = ReportFeatures(
        report_id=0, organization_id=0, report_type="LOST", status="OPEN", category_id=1, category_kind="BAGS",
        title="حقيبة ظهر سوداء", color="BLACK", brand="Samsonite",
        description="حقيبة ظهر سوداء من سامسونايت عليها ملصق أخضر صغير وبداخلها لابتوب وشاحن",
        place=Place(1, "صالة المغادرة", "1"), event_datetime=now - timedelta(hours=5),
    )
    found = ReportFeatures(
        report_id=0, organization_id=0, report_type="FOUND", status="OPEN", category_id=1, category_kind="BAGS",
        title="شنطة ظهر", color="BLACK", brand="سامسونايت",
        description="شنطة ظهر لونها أسود ماركة سامسونايت مع ستيكر أخضر، وجدت قرب البوابة",
        place=Place(2, "صالة المغادرة", "1"), event_datetime=now - timedelta(hours=2),
    )
    return {"lost": lost, "found": found, "result": score_pair(lost, found)}


def landing(request):
    return render(request, "main/landing.html", {"sectors": SECTORS, "faqs": FAQS, "demo": engine_demo()})


def privacy(request):
    return render(request, "main/privacy.html")


def terms(request):
    return render(request, "main/terms.html")


def ui_showcase(request):
    return render(request, "main/ui_showcase.html", {
        "demo_statuses": list(Report.Status.choices),
        "demo_scores": [96, 78, 58],
    })



# ---------------------------------------------------------------------------
# Error pages (no traceback ever reaches the user)
# ---------------------------------------------------------------------------
def error_403(request, exception=None):
    return render(request, "main/errors/403.html", {"reason": str(exception) if exception else ""}, status=403)


def error_404(request, exception=None):
    return render(request, "main/errors/404.html", status=404)


def error_500(request):
    """Rendered without context processors: they may be what failed (DB, middleware state)."""
    return HttpResponseServerError(loader.get_template("main/errors/500.html").render())
