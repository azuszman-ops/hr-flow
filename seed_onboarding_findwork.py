"""
Treści Find Work do modułu Onboarding (materiały przysłane 13.10 i 16-20.11.2026).

Tworzy dwa segmenty:
  1. „Szkolenie BHP": 13 modułów, każdy z prezentacją PDF w 5 językach (pl/en/uk/es/ru).
     Pracownik widzi PDF w swoim języku (kolumna onboarding_attachments.lang).
  2. „Biuro: legalizacja i rekrutacja": 4 moduły z prezentacjami po polsku.

Pliki PDF NIE są w repo (dane klienta). Katalog z materiałami podaje się flagą:
  .venv/bin/python seed_onboarding_findwork.py --materialy ~/outreach/find-work/onboarding_materialy
Flagi:
  --usun-demo   usuwa segmenty demo (Automotive 1, Magazyn 2, Piekarnia, Back office);
                osoby z tych segmentów przechodzą do „Szkolenie BHP" (z Back office do segmentu biurowego)
Skrypt jest powtarzalny: drugi bieg aktualizuje moduły i podmienia pliki, nie dubluje.
Na produkcji: DATABASE_URL=<public url> .venv/bin/python seed_onboarding_findwork.py --materialy ... [--usun-demo]
"""
import asyncio
import os
import sys

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import select, text, delete
from app.database import AsyncSessionLocal
from app.models import Tenant
import app.api.onboarding  # noqa: rejestruje modele onboardingu
from app.models_onboarding import (
    OnboardingSegment, OnboardingModule, OnboardingModuleTranslation, OnboardingAttachment, OnboardingPerson,
)

LANGS = ["pl", "en", "uk", "es", "ru"]
DEMO_SEGMENTS = ["Automotive 1", "Magazyn 2", "Piekarnia", "Back office"]
SEG_BHP = "Szkolenie BHP"
SEG_BIURO = "Biuro: legalizacja i rekrutacja"

# Tytuły z pierwszych stron prezentacji (te same w każdym języku co w PDF).
BHP = [
    {"pl": "BHP: podstawowe pojęcia i definicje",
     "en": "Occupational health and safety: key concepts and definitions",
     "uk": "Охорона праці: основні поняття та визначення",
     "es": "Seguridad y salud en el trabajo: conceptos y definiciones",
     "ru": "Охрана труда: основные понятия и определения"},
    {"pl": "Obowiązki pracodawcy", "en": "Employer responsibilities", "uk": "Обов’язки роботодавця",
     "es": "Obligaciones del empleador", "ru": "Обязанности работодателя"},
    {"pl": "Obowiązki pracowników", "en": "Employee responsibilities", "uk": "Обов’язки працівників",
     "es": "Obligaciones de los trabajadores", "ru": "Обязанности работников"},
    {"pl": "Odpowiedzialność za naruszenie zasad BHP", "en": "Liability for occupational safety violations",
     "uk": "Відповідальність за порушення правил охорони праці",
     "es": "Responsabilidad por incumplimientos de seguridad laboral",
     "ru": "Ответственность за нарушение правил охраны труда"},
    {"pl": "Ergonomia: bezpieczne i komfortowe stanowisko pracy", "en": "Ergonomics: a safe and comfortable workstation",
     "uk": "Ергономіка: безпечне та зручне робоче місце", "es": "Ergonomía: un puesto de trabajo seguro y cómodo",
     "ru": "Эргономика: безопасное и удобное рабочее место"},
    {"pl": "Ocena ryzyka zawodowego", "en": "Occupational risk assessment", "uk": "Оцінка професійного ризику",
     "es": "Evaluación de riesgos laborales", "ru": "Оценка профессионального риска"},
    {"pl": "Wypadki przy pracy", "en": "Workplace accidents", "uk": "Нещасні випадки на виробництві",
     "es": "Accidentes laborales", "ru": "Несчастные случаи на производстве"},
    {"pl": "Odzież robocza i środki ochrony indywidualnej", "en": "Workwear and personal protective equipment",
     "uk": "Робочий одяг і засоби індивідуального захисту", "es": "Ropa de trabajo y equipos de protección individual",
     "ru": "Рабочая одежда и средства индивидуальной защиты"},
    {"pl": "Dofinansowanie do okularów i posiłki profilaktyczne", "en": "Corrective eyewear, preventive meals and drinks",
     "uk": "Окуляри, профілактичне харчування та напої", "es": "Gafas, comidas preventivas y bebidas",
     "ru": "Очки, профилактическое питание и напитки"},
    {"pl": "Wstęp do ochrony przeciwpożarowej", "en": "Introduction to fire protection",
     "uk": "Вступ до протипожежного захисту", "es": "Introducción a la protección contra incendios",
     "ru": "Введение в противопожарную защиту"},
    {"pl": "Gaśnice i podręczny sprzęt gaśniczy", "en": "Fire extinguishers and portable firefighting equipment",
     "uk": "Вогнегасники та інші первинні засоби пожежогасіння",
     "es": "Extintores y otros equipos portátiles contra incendios",
     "ru": "Огнетушители и другие первичные средства пожаротушения"},
    {"pl": "Zasady udzielania pierwszej pomocy", "en": "First aid principles", "uk": "Правила надання першої допомоги",
     "es": "Principios de primeros auxilios", "ru": "Правила оказания первой помощи"},
    {"pl": "Czynniki środowiska pracy", "en": "Work environment factors", "uk": "Чинники робочого середовища",
     "es": "Factores del entorno de trabajo", "ru": "Факторы рабочей среды"},
]

BODY = {
    "pl": "Otwórz prezentację poniżej i przeczytaj ją do końca. Liczba stron: {n}.\n\n"
          "Po przeczytaniu wróć na tę stronę i potwierdź przyciskiem na dole, że znasz i rozumiesz treść.",
    "en": "Open the presentation below and read it to the end. Number of pages: {n}.\n\n"
          "When you finish, come back to this page and confirm with the button at the bottom that you have read and understood it.",
    "uk": "Відкрийте презентацію нижче і прочитайте її до кінця. Кількість сторінок: {n}.\n\n"
          "Після прочитання поверніться на цю сторінку і підтвердьте кнопкою внизу, що ви ознайомилися зі змістом і розумієте його.",
    "es": "Abre la presentación de abajo y léela hasta el final. Número de páginas: {n}.\n\n"
          "Cuando termines, vuelve a esta página y confirma con el botón de abajo que has leído y entendido el contenido.",
    "ru": "Откройте презентацию ниже и прочитайте её до конца. Количество страниц: {n}.\n\n"
          "После прочтения вернитесь на эту страницу и подтвердите кнопкой внизу, что вы ознакомились с содержанием и понимаете его.",
}
CAPTION = {"pl": "Prezentacja", "en": "Presentation", "uk": "Презентація", "es": "Presentación", "ru": "Презентация"}

BIURO = [
    ("Wprowadzenie do pracy w dziale legalizacji", "Legalizacja.pdf"),
    ("Facebook dla rekrutera", "rekrutacja Facebook.pdf"),
    ("TikTok jako kanał rekrutacyjny", "rekrutacja Tik Tok.pdf"),
    ("Bot rekrutacyjny w Telegramie (SendPulse)", "rekrutacja czatbot.pdf"),
]

LANG_WORDS = {"pl": "pl", "en": "en", "uk": "uk", "es": "es", "ru": "ru", "english": "en", "ukrainian": "uk",
              "spanish": "es", "russian": "ru", "prezentacja": "pl"}
# Liczba stron prezentacji (taka sama we wszystkich wersjach językowych danej części).
BHP_PAGES = [9, 10, 10, 7, 9, 9, 24, 17, 16, 18, 17, 32, 22]
BIURO_PAGES = [14, 17, 37, 29]


def file_lang(filename: str) -> str | None:
    """BHP_Czesc_II_EN.pdf -> en, OHS_presentation_Spanish_1.pdf -> es, BHP_prezentacja_1.pdf -> pl."""
    found = {LANG_WORDS[t] for t in filename.lower().rsplit(".", 1)[0].split("_") if t in LANG_WORDS}
    return found.pop() if len(found) == 1 else None


def minutes(pages: int) -> int:
    return max(4, round(pages * 0.6))


async def upsert_segment(db, tenant_id: int, name: str, description: str, order: int) -> OnboardingSegment:
    seg = (await db.execute(select(OnboardingSegment).where(
        OnboardingSegment.tenant_id == tenant_id, OnboardingSegment.name == name))).scalars().first()
    if not seg:
        seg = OnboardingSegment(tenant_id=tenant_id, name=name)
        db.add(seg)
    seg.description, seg.sort_order, seg.is_active = description, order, True
    await db.flush()
    return seg


async def upsert_module(db, seg_id: int, order: int, title: str, body: str, mins: int) -> OnboardingModule:
    mod = (await db.execute(select(OnboardingModule).where(
        OnboardingModule.segment_id == seg_id, OnboardingModule.sort_order == order))).scalars().first()
    if not mod:
        mod = OnboardingModule(segment_id=seg_id, sort_order=order, title=title)
        db.add(mod)
    mod.title, mod.body, mod.estimated_minutes, mod.is_active = title, body, mins, True
    await db.flush()
    # pliki podmieniamy w całości (tłumaczenia też), potwierdzenia pracowników zostają
    await db.execute(delete(OnboardingAttachment).where(OnboardingAttachment.module_id == mod.id))
    await db.execute(delete(OnboardingModuleTranslation).where(OnboardingModuleTranslation.module_id == mod.id))
    return mod


async def main():
    if "--materialy" not in sys.argv:
        print("Podaj katalog: --materialy <ścieżka do onboarding_materialy>"); sys.exit(1)
    root = os.path.expanduser(sys.argv[sys.argv.index("--materialy") + 1])
    usun_demo = "--usun-demo" in sys.argv

    # Najpierw komplet plików z dysku: brak któregokolwiek = nic nie zapisujemy.
    bhp_files = []
    for i in range(1, 14):
        d = os.path.join(root, "BHP", f"czesc_{i:02d}")
        found = {}
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(".pdf"):
                lang = file_lang(f)
                if not lang or lang in found:
                    print(f"STOP: nie rozpoznaję języka pliku albo dubel: {d}/{f}"); sys.exit(1)
                found[lang] = (f, open(os.path.join(d, f), "rb").read())
        if sorted(found) != sorted(LANGS):
            print(f"STOP: część {i} ma języki {sorted(found)}, oczekiwane {sorted(LANGS)}"); sys.exit(1)
        bhp_files.append(found)
    biuro_files = []
    for title, fname in BIURO:
        biuro_files.append((title, fname, open(os.path.join(root, "Materialy_2026-10-13", fname), "rb").read()))
    for group in bhp_files:
        for f, data in group.values():
            assert len(data) <= 8 * 1024 * 1024 and data[:4] == b"%PDF", f
    for _, f, data in biuro_files:
        assert len(data) <= 8 * 1024 * 1024 and data[:4] == b"%PDF", f

    async with AsyncSessionLocal() as db:
        await db.execute(text("ALTER TABLE onboarding_attachments ADD COLUMN IF NOT EXISTS lang VARCHAR(5)"))
        await db.execute(text("ALTER TABLE onboarding_modules ADD COLUMN IF NOT EXISTS video_i18n TEXT"))
        await db.commit()
        tenant = (await db.execute(select(Tenant).where(Tenant.slug == "find-work"))).scalar_one_or_none()
        if not tenant:
            print("Brak tenanta find-work"); sys.exit(1)

        seg = await upsert_segment(db, tenant.id, SEG_BHP, "Szkolenie BHP w 13 częściach, prezentacje w 5 językach", 1)
        for i, (titles, files) in enumerate(zip(BHP, bhp_files), start=1):
            pages = BHP_PAGES[i - 1]
            mod = await upsert_module(db, seg.id, i, titles["pl"], BODY["pl"].format(n=pages), minutes(pages))
            for j, lang in enumerate(LANGS, start=1):
                fname, data = files[lang]
                db.add(OnboardingAttachment(
                    module_id=mod.id, filename=fname, content_type="application/pdf", size=len(data), data=data,
                    lang=lang, caption=f"{CAPTION[lang]}: {titles[lang]}", sort_order=j))
                if lang != "pl":
                    db.add(OnboardingModuleTranslation(module_id=mod.id, lang=lang, title=titles[lang],
                                                       body=BODY[lang].format(n=pages)))
        print(f"{SEG_BHP}: 13 modułów, {13 * len(LANGS)} plików PDF")

        seg2 = await upsert_segment(db, tenant.id, SEG_BIURO, "Materiały dla pracowników biura (po polsku)", 2)
        for i, (title, fname, data) in enumerate(biuro_files, start=1):
            pages = BIURO_PAGES[i - 1]
            mod = await upsert_module(db, seg2.id, i, title, BODY["pl"].format(n=pages), minutes(pages))
            db.add(OnboardingAttachment(
                module_id=mod.id, filename=fname, content_type="application/pdf", size=len(data), data=data,
                lang=None, caption=f"Prezentacja: {title}", sort_order=1))
        print(f"{SEG_BIURO}: {len(biuro_files)} moduły")

        if usun_demo:
            demo = (await db.execute(select(OnboardingSegment).where(
                OnboardingSegment.tenant_id == tenant.id, OnboardingSegment.name.in_(DEMO_SEGMENTS)))).scalars().all()
            ids = [s.id for s in demo]
            if ids:
                persons = (await db.execute(select(OnboardingPerson).where(
                    OnboardingPerson.segment_id.in_(ids)))).scalars().all()
                biuro_demo = {s.id for s in demo if s.name == "Back office"}
                for p in persons:
                    p.segment_id = seg2.id if p.segment_id in biuro_demo else seg.id
                    p.completed_at = None
                await db.flush()
                for s in demo:
                    await db.delete(s)
                print(f"Usunięto segmenty demo: {len(ids)}; osoby przeniesione do nowych segmentów: {len(persons)}")
            else:
                print("Segmentów demo już nie ma")
        await db.commit()
        print(f"Gotowe. Panel: /admin/{tenant.id}/onboarding/segments   Strona pracownika: /o/{tenant.slug}")


if __name__ == "__main__":
    asyncio.run(main())
