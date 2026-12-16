"""Generate reproducible synthetic demo datasets for the NLP and URL pipelines.

IMPORTANT: these datasets exist so the project is runnable end-to-end without
external downloads. They are intentionally small/naive and MUST be replaced by
real, licensed, anonymised datasets before any performance claim is made.
See docs/MLOPS.md.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ml.common.data import RAW_DIR, ensure_dir  # noqa: E402

rng = random.Random(42)

PHISHING_URLS = [
    "http://secure-login-verify.xyz/account/update",
    "https://paypa1-secure.com/login",
    "http://192.168.10.4:8080/verify?id=9283",
    "https://bit.ly/3xPhish",
    "http://google-security-check.top/confirm",
    "https://amaz0n-account-update.info/verify",
    "http://free-prize-winner.click/claim?user=123",
    "https://xn--pypal-4ve.com/login",
    "http://maroc-telecom-facture.xyz/pay",
    "https://attijari-verification.secure-login.gq/verify",
    "http://win-money-fast.buzz/prize",
    "https://dhl-colis-bloque.top/pay",
    "http://update-your-bank-account.work/login",
    "https://cmi-paiement-securise.info/verify",
    "http://cl1ck-here-for-prize.tk/win",
]

LEGIT_URLS = [
    "https://www.google.com",
    "https://www.amazon.fr/orders",
    "https://fr.wikipedia.org/wiki/Maroc",
    "https://github.com/opencv/opencv",
    "https://www.microsoft.com/fr-fr/security",
    "https://www.orange.ma/fr/particuliers",
    "https://www.inwi.ma/offres",
    "https://www.maroctelecom.ma/particuliers",
    "https://www.gov.ma",
    "https://www.education.ma",
    "https://stackoverflow.com/questions",
    "https://www.linkedin.com/feed",
    "https://www.apple.com/fr/mac",
    "https://www.netflix.com/browse",
    "https://www.cihbank.ma/fr/particuliers",
    "https://www.attijariwafa.com",
    "https://www.bmcebank.ma",
    "https://support.google.com/mail",
]

HAM_SMS = [
    "Salut, on se voit à {time} aujourd'hui ?",
    "Votre commande {order} a été expédiée, livraison prévue demain.",
    "Réunion à {time} salle {room}, merci de confirmer.",
    "مرحبا، كيف حالك؟ نتلاقاو غدا على الساعة {time}.",
    "wach nta mzyan? nchoufek ghedda insha allah.",
    "Votre code de vérification est {code}. Ne le partagez avec personne.",
    "Rappel: rendez-vous chez le médecin demain à {time}.",
    "Merci pour votre achat, votre facture est dans votre espace client.",
    "عيد ميلاد سعيد، نتمنى لك سنة سعيدة.",
    "salam, lkhedma dialna mzyana, choukran bezaf.",
    "N'oublie pas d'appeler maman ce soir.",
    "Le match commence à {time}, tu viens ?",
    "Bonne nouvelle, le colis {order} est arrivé au point relais.",
]

HAM_EMAIL = [
    "Bonjour, veuillez trouver ci-joint le compte rendu de la réunion.",
    "Votre abonnement a été renouvelé avec succès.",
    "Merci de confirmer votre présence à l'événement de {time}.",
    "مرحبا، أرفق لكم التقرير الأسبوعي، شكرا.",
    "salam, hani sift lik les documents li tlebti, choukran.",
    "Votre commande {order} est en cours de livraison.",
    "Nous vous informons que votre demande a été traitée.",
    "Rappel de votre rendez-vous prévu le {date}.",
    "Voici le programme de la formation de cette semaine.",
    "Votre facture mensuelle est disponible dans votre espace client.",
    "Merci de votre confiance, l'équipe {company}.",
    "Le projet avance bien, prochaine réunion lundi.",
]

SPAM_SMS = [
    "Félicitations! Vous avez gagné {money} MAD. Cliquez ici: {url}",
    "URGENT: votre compte sera suspendu. Vérifiez maintenant {url}",
    "Vous êtes le gagnant de notre loterie, réclamez {money} DH sur {url}",
    "عاجل! اربح {money} درهم الآن، انقر هنا {url}",
    "Gagne {money} DH daba, clique ici {url}",
    "Votre colis est bloqué, payez les frais sur {url}",
    "Dernier avis: confirmez vos informations bancaires {url}",
    "Sécurité: connexion suspecte détectée, vérifiez {url}",
    "Offre exclusive: {money} DH gratuit, réclamez sur {url}",
    "Votre carte a été bloquée, réactivation sur {url}",
    "Réclamez votre cadeau maintenant: {url}",
    "Compte suspendu. Confirmez votre mot de passe ici {url}",
]

SPAM_EMAIL = [
    "Félicitations, vous avez été sélectionné pour recevoir {money} MAD. Cliquez ici: {url}",
    "Alerte de sécurité: votre compte bancaire nécessite une vérification immédiate {url}",
    "Facture impayée: réglez maintenant pour éviter la suspension {url}",
    "Vous avez gagné un iPhone, réclamez votre prix {url}",
    "Votre mot de passe expire, mettez-le à jour ici {url}",
    "عاجل! حسابك سيتم إغلاقه، يرجى التحقق من خلال {url}",
    "Votre paiement a échoué, mettez à jour vos informations {url}",
    "Dernière chance: remboursement de {money} MAD en attente {url}",
    "Votre colis {order} est bloqué, payez les frais de douane {url}",
    "Offre limitée: bonus de {money} DH, cliquez ici {url}",
]

SENDERS_HAM = ["+2126 12 34 56 78", "contact@company.ma", "ami@gmail.com", "support@orange.ma", "prof@univ.ma"]
SENDERS_SPAM = ["+2127 00 11 22 33", "no-reply@secure-verify.xyz", "promo@win-money.tk", "alert@bank-update.info"]
COMPANIES = ["SpamGuard", "Université", "Orange", "inwi", "Maroc Telecom", "Acme SARL"]


def _fill(template: str, phishing: bool) -> str:
    return template.format(
        time=rng.choice(["10h", "14h30", "18h", "9h", "20h"]),
        order=rng.randint(10000, 99999),
        room=rng.choice(["A12", "B7", "salle 3", "amphi 2"]),
        code=rng.randint(100000, 999999),
        date=rng.choice(["lundi", "mardi", "12/01/2027", "5 janvier"]),
        company=rng.choice(COMPANIES),
        money=rng.choice(["1000", "5000", "10000", "25000", "50000"]),
        url=rng.choice(PHISHING_URLS) if phishing else rng.choice(LEGIT_URLS),
    )


def build_nlp_dataset() -> pd.DataFrame:
    rows: list[dict] = []
    per_channel_label = 500
    for channel, ham_templates, spam_templates, ham_senders, spam_senders in [
        ("SMS", HAM_SMS, SPAM_SMS, SENDERS_HAM, SENDERS_SPAM),
        ("EMAIL", HAM_EMAIL, SPAM_EMAIL, SENDERS_HAM, SENDERS_SPAM),
    ]:
        for label, templates, senders, is_spam in [
            ("HAM", ham_templates, ham_senders, False),
            ("SPAM", spam_templates, spam_senders, True),
        ]:
            for _ in range(per_channel_label):
                template = rng.choice(templates)
                content = _fill(template, is_spam)
                # Occasionally enrich legitimate messages with a benign link.
                if not is_spam and channel == "EMAIL" and rng.random() < 0.25:
                    content += f" Plus d'infos: {rng.choice(LEGIT_URLS)}"
                rows.append(
                    {
                        "channel": channel,
                        "label": label,
                        "sender": rng.choice(senders),
                        "subject": (
                            rng.choice(
                                ["Votre commande", "Réunion", "Newsletter", "تقرير", "Notification"]
                                if not is_spam
                                else ["URGENT", "Félicitations", "Alerte sécurité", "عاجل", "Dernier avis"]
                            )
                            if channel == "EMAIL"
                            else ""
                        ),
                        "content": content,
                    }
                )
    df = pd.DataFrame(rows).drop_duplicates(subset=["content"]).reset_index(drop=True)
    return df.sample(frac=1.0, random_state=42).reset_index(drop=True)


LEGIT_DOMAINS = [
    "google.com", "amazon.fr", "wikipedia.org", "github.com", "microsoft.com",
    "orange.ma", "inwi.ma", "maroctelecom.ma", "gov.ma", "education.ma",
    "stackoverflow.com", "linkedin.com", "apple.com", "netflix.com", "cihbank.ma",
    "attijariwafa.com", "bmcebank.ma", "lemonde.fr", "hespress.com", "mozilla.org",
]

LOOKALIKE_DOMAINS = [
    "paypa1.com", "g00gle-login.net", "amaz0n-account.info", "faceb00k-security.xyz",
    "micros0ft-update.top", "orange-verification.tk", "inwi-recharge.click",
    "maroc-telecom-facture.xyz", "attijari-secure.gq", "cihbank-verify.work",
    "netflix-billing.buzz", "apple-id-confirm.loan",
]

SUSPICIOUS_TLDS = ["xyz", "top", "click", "tk", "gq", "buzz", "work", "loan", "win", "stream", "zip"]
PATH_WORDS = ["login", "verify", "secure", "update", "account", "confirm", "payment", "recover", "unlock"]
NORMAL_PATHS = ["", "/", "/about", "/products", "/search", "/profile", "/news", "/help/faq", "/account/settings", "/orders", "/contact", "/blog"]


def _legit_url() -> str:
    domain = rng.choice(LEGIT_DOMAINS)
    path = rng.choice(NORMAL_PATHS)
    if rng.random() < 0.3:
        path = f"/search?q={rng.choice(['maroc', 'python', 'ml', 'news'])}&page={rng.randint(1, 9)}"
    if rng.random() < 0.2:
        path += f"/{rng.randint(1000, 999999)}"
    scheme = "https" if rng.random() < 0.9 else "http"
    host = f"www.{domain}" if rng.random() < 0.5 else domain
    return f"{scheme}://{host}{path}"


def _phishing_url() -> str:
    kind = rng.randint(0, 7)
    keyword = rng.choice(PATH_WORDS)
    tld = rng.choice(SUSPICIOUS_TLDS)
    if kind == 0:
        ip = f"{rng.randint(1, 223)}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
        return f"http://{ip}:{rng.choice([80, 8080, 8000, 443])}/{keyword}?id={rng.randint(1000, 99999)}"
    if kind == 1:
        return f"https://{rng.choice(LOOKALIKE_DOMAINS)}/{keyword}"
    if kind == 2:
        return f"http://{keyword}-{rng.choice(['verify', 'secure', 'update'])}.{tld}/{keyword}?user={rng.randint(1, 9999)}"
    if kind == 3:
        brand = rng.choice(["google", "paypal", "amazon", "apple", "orange"])
        return f"https://secure.login.{brand}.verify.{tld}/{keyword}/{rng.randint(1, 9999)}"
    if kind == 4:
        brand = rng.choice(["paypal", "google", "amazon", "bank"])
        return f"http://{brand}.com@evil-{rng.randint(1, 99)}.{tld}/{keyword}"
    if kind == 5:
        return f"https://xn--{rng.choice(['pypal-4ve', 'gogle-3ve', 'amzon-2we'])}.com/{keyword}"
    if kind == 6:
        encoded = "".join(f"%{rng.randint(16, 99):02x}" for _ in range(rng.randint(3, 8)))
        return f"http://{keyword}-{rng.randint(1, 99)}.{tld}/{encoded}?{keyword}=1&token={rng.randint(1000, 999999)}"
    return f"http://{rng.choice(['win', 'free', 'gift', 'promo'])}-{keyword}.{tld}/{keyword}/{rng.randint(1, 99999)}"


def build_url_dataset() -> pd.DataFrame:
    rows: list[dict] = []
    for _ in range(1600):
        rows.append({"url": _legit_url(), "label": "LEGITIMATE"})
    for _ in range(1600):
        rows.append({"url": _phishing_url(), "label": "PHISHING"})
    df = pd.DataFrame(rows).drop_duplicates(subset=["url"]).reset_index(drop=True)
    return df.sample(frac=1.0, random_state=42).reset_index(drop=True)


def main() -> None:
    ensure_dir(RAW_DIR)
    nlp_df = build_nlp_dataset()
    nlp_path = RAW_DIR / "nlp_messages.csv"
    nlp_df.to_csv(nlp_path, index=False, encoding="utf-8")
    print(f"NLP dataset: {len(nlp_df)} rows -> {nlp_path}")

    url_df = build_url_dataset()
    url_path = RAW_DIR / "urls.csv"
    url_df.to_csv(url_path, index=False, encoding="utf-8")
    print(f"URL dataset: {len(url_df)} rows -> {url_path}")


if __name__ == "__main__":
    main()
