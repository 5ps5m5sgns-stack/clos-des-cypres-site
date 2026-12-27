# -*- coding: utf-8 -*-
"""Mise en page « magazine » des articles du blog (appelé par tools/build_blog.py).

Ce module ne change JAMAIS le contenu : il reçoit les blocs HTML déjà fabriqués par build_blog.py (paragraphes, titres,
photos, tableaux…) et les range dans la grille du format choisi. Aucun mot n'est ajouté ni retiré ; les seuls signes
ajoutés le sont en CSS (magazine.css) et sont des chiffres ou des filets décoratifs.

Champs du front matter (tous facultatifs) :
  format:    recit | balade | dossier | chiffres | comparatif | repertoire
  cadrage:   50% 40%        point de la photo d'ouverture à garder visible quand elle est recadrée
  ouverture: a | b | c      dessin de l'ouverture ; sans ce champ, l'outil alterne pour que deux articles voisins diffèrent
  emprunts:  ancre-du-chapitre=article/nom, …    photo d'un autre article reprise ici, légende et crédit compris
  photos:    nom=place@x% y%, nom2=place    place d'une photo du texte (nom du fichier sans extension)

Places admises : bord-droit, bord-gauche, bande, encadree, arche, large, pleine (d'un bord à l'autre de l'écran, entre deux chapitres). Sans indication, elles alternent toutes seules.
"""
from __future__ import annotations

import html
import re

FORMATS = ("recit", "balade", "dossier", "chiffres", "comparatif", "repertoire")
OUVERTURES = {"recit": ("a",), "balade": ("a", "b"), "dossier": ("a", "b", "c"), "chiffres": ("a", "b"),
              "comparatif": ("a", "b", "c"), "repertoire": ("a", "b")}
PLACES = ("bord-droit", "bord-gauche", "bande", "encadree", "arche", "large", "pleine")
# Ordre dans lequel les photos du texte se placent quand le front matter ne dit rien (jamais deux fois de suite la même).
CYCLES = {
    "recit": ("bord-droit", "encadree", "bande"),
    "balade": ("bord-droit", "arche", "bande", "bord-gauche"),
    "dossier": ("bord-droit", "encadree", "bande"),
    "chiffres": ("encadree", "bord-droit"),
    "comparatif": ("bande", "encadree"),
    "repertoire": ("bande", "encadree"),
}
EN_PAIRE = ("encadree", "arche")          # places qui mettent la photo à côté du texte
NB = "\u00a0"
PLEIN_CADRE = 1400                        # largeur minimale d'une photo d'ouverture pour aller d'un bord à l'autre

# Largeurs d'affichage réelles de la photo d'ouverture (attribut sizes), par format.
# Sur téléphone, une photo plein cadre haute est recadrée : elle s'affiche plus large que l'écran.
OUVERTURE_SIZES = {
    "recit": "(max-width: 40rem) 260vw, 100vw",
    "balade": "(max-width: 40rem) 190vw, 100vw",
    "dossier": "(max-width: 40rem) 150vw, 100vw",
    "chiffres": "(min-width: 60rem) 62rem, 100vw",
    "comparatif": "(min-width: 64rem) 75vw, 130vw",
    "repertoire": "100vw",
    "repertoire-b": "(max-width: 40rem) 210vw, 100vw",
    "comparatif-c": "(max-width: 40rem) 130vw, 100vw",
    "chiffres-b": "(min-width: 60rem) 60vw, 100vw",
    "balade-b": "(min-width: 60rem) 66rem, 110vw",
    "dossier-b": "(min-width: 60rem) 80vw, 100vw",
}


# ------------------------------------------------------------------------------------- petits outils
def texte(fragment):
    t = html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace(NB, " ")
    return re.sub(r"\s+", " ", t).strip()


def mots(fragment):
    return len(re.findall(r"\w+", texte(fragment)))


def nature(bloc):
    m = re.match(r'<(\w+)(?:[^>]*?\bclass="([\w-]+))?', bloc)
    if not m:
        return "autre"
    balise, classe = m.group(1), m.group(2) or ""
    if balise == "div":
        return {"table-scroll": "tableau", "cta-block": "appel"}.get(classe, classe)
    return {"figure": "photo"}.get(balise, balise)


def avec_classe(bloc, classe):
    """Ajoute une classe à la première balise du bloc."""
    m = re.match(r"<\w+[^>]*>", bloc)
    tag = m.group(0)
    if ' class="' in tag:
        neuf = tag.replace(' class="', ' class="%s ' % classe, 1)
    else:
        neuf = re.sub(r"^<(\w+)", r'<\1 class="%s"' % classe, tag, count=1)
    return neuf + bloc[m.end():]


def lire_photos(valeur):
    """« nom=place@30% 50%, nom2=place » -> {nom: (place, position)} ; lève ValueError si c'est mal écrit."""
    out = {}
    for item in [x.strip() for x in (valeur or "").split(",") if x.strip()]:
        m = re.match(r"^([\w-]+)=([a-z-]+)(?:@(\d{1,3}% \d{1,3}%))?$", item)
        if not m or m.group(2) not in PLACES:
            raise ValueError("« %s » (attendu : nom-du-fichier=place@50%% 50%%, places : %s)" % (item, ", ".join(PLACES)))
        out[m.group(1)] = (m.group(2), m.group(3) or "")
    return out


def lire_emprunts(valeur):
    """« ancre=article/nom, … » -> [(ancre, article, nom)] ; lève ValueError si c'est mal écrit."""
    out = []
    for item in [x.strip() for x in (valeur or "").split(",") if x.strip()]:
        m = re.match(r"^([a-z0-9-]+)=([a-z0-9-]+)/([\w-]+)$", item)
        if not m:
            raise ValueError("« %s » (attendu : ancre-du-chapitre=article/nom-du-fichier)" % item)
        out.append(m.groups())
    return out


def ouvertures_possibles(format_, largeur, titre):
    """Dessins d'ouverture que la photo et le titre permettent."""
    out = [o for o in OUVERTURES[format_] if not (o == "c" and (
        (format_ == "dossier" and largeur < PLEIN_CADRE) or (format_ == "comparatif" and " :" not in titre.replace(NB, " "))))]
    return out


def attribuer_ouvertures(articles):
    """`articles` : du plus récent au plus ancien. On part du plus ancien : publier un article ne change pas les autres.
    Deux articles voisins du même format n'ont jamais le même dessin ; un champ `ouverture` explicite est respecté."""
    rang = {}
    for i in range(len(articles) - 1, -1, -1):
        a = articles[i]
        if not a.format:
            continue
        n = rang[a.format] = rang.get(a.format, -1) + 1
        if a.ouverture:
            continue
        choix = ouvertures_possibles(a.format, a.image_w or 0, a.title)
        voisins = {articles[j].ouverture for j in (i - 1, i + 1) if 0 <= j < len(articles) and articles[j].format == a.format}
        libres = [o for o in choix if o not in voisins] or choix
        a.ouverture = choix[n % len(choix)] if choix[n % len(choix)] in libres else libres[n % len(libres)]


# ------------------------------------------------------------------------------------- titres et chiffres
def titre_en_deux(inner):
    """« Sujet : précision » -> deux lignes de tailles différentes. Le texte ne change pas."""
    m = re.match(r"^(.+?&nbsp;[:?])\s+(.+)$", inner, re.S)
    if not m:
        return '<span class="t1">%s</span>' % inner
    return '<span class="t1">%s</span> <span class="t2">%s</span>' % (m.group(1), m.group(2))


def insecables(inner):
    """« s'applique-t-il », « qu'est-ce » : le mot entier dans un <span>, pour ne pas le couper au trait d'union."""
    if "<" in inner:
        return inner
    return re.sub(r"(?<!\S)(?=\S*\w-\w)([^\s&]{4,18})(?!\S|&)", r'<span class="m-uni">\1</span>', inner)


UNITE = r"(?:€|%|m²|km|min(?:utes)?|h|jours?|mois|ans|habitants|mètres|m)"
NOMBRE_RE = re.compile(r"(?<![\w,.×/-])(\d(?:[\d\u00a0]*\d)?(?:,\d+)?(?: (?:à|et) \d+)?[ \u00a0]" + UNITE + r")(?![\w²])(,?)")


def detache_chiffre(li):
    """Met en valeur LE chiffre d'une phrase (celui qui suit « soit », sinon le premier), sans rien répéter."""
    parts = re.split(r"(<[^>]+>)", li.replace("&nbsp;", NB))
    trouves, dans = [], 0
    for k, p in enumerate(parts):
        if p.startswith("<"):
            dans += (p.startswith(("<a", "<strong"))) - (p.startswith(("</a", "</strong")))
            continue
        if dans == 0:
            trouves += [(k, m, p[:m.start()].rstrip().endswith("soit")) for m in NOMBRE_RE.finditer(p)]
    if not trouves:
        return None
    k, m, _ = next((t for t in trouves if t[2]), trouves[0])
    p = parts[k]
    virgule = '<span class="m-vh">,</span>' if m.group(2) else ""
    nombre = re.sub(r"[ \u00a0]([a-zè]{4,}|ans)$", r' <span class="m-unite">\1</span>', m.group(1))      # « 90 jours » : l'unité en plus petit
    avant, apres = p[:m.start()], p[m.end():]
    ouvrante = "(" if avant.endswith("(") else ""                       # « (1,5 km) », « 3 000 €. » : la ponctuation reste avec le chiffre
    suite = re.match(r"[).;]*", apres).group(0) if not virgule else ""
    if ouvrante:
        avant = avant[:-1]
    parts[k] = avant + '<b class="m-nb">%s%s%s</b>%s' % (ouvrante, nombre, suite, virgule) + apres[len(suite):]
    return "".join(parts).replace(NB, "&nbsp;")


def items(liste):
    """Éléments <li> de premier niveau d'une liste."""
    out, prof, debut = [], 0, 0
    for m in re.finditer(r"<(/?)li>", liste):
        if not m.group(1):
            if prof == 0:
                debut = m.start()
            prof += 1
        else:
            prof -= 1
            if prof == 0:
                out.append(liste[debut:m.end()])
    return out


def cle_definition(li):
    """« <strong>Mot</strong> : suite » -> intitulé (avec son deux-points) et définition, dans deux <span>."""
    if re.search(r"</strong>(?:&nbsp;|\s)*[;.,:]?</li>$", li) and li.count("<strong>") == 1:      # rien après l'intitulé
        return re.sub(r"^(<li[^>]*>)(.*)</li>$", r'\1<span class="m-cle m-cle--seul">\2</span></li>', li, count=1, flags=re.S)
    return re.sub(r'^(<li[^>]*>)(<strong>.*?</strong>(?:(?:&nbsp;)?[:,.])?)\s*(.*)</li>$',
                  r'\1<span class="m-cle">\2</span> <span class="m-def">\3</span></li>', li, count=1, flags=re.S)


def liste(bloc):
    """Liste dont chaque point commence par des mots en gras -> « fiche » (intitulé à gauche, texte à droite)."""
    lis = items(bloc)
    ordonnee = bloc.startswith("<ol")
    if lis and all(li.startswith("<li><strong>") for li in lis):
        neuf = [cle_definition(li) for li in lis]
        corps = bloc
        for a, b in zip(lis, neuf):
            corps = corps.replace(a, b, 1)
        return avec_classe(corps, "m-etapes m-etapes--titre" if ordonnee else "m-fiche")
    return avec_classe(bloc, "m-etapes" if ordonnee else "m-liste")


CELLULE_NB = re.compile(r"^(?:environ |≈ |de |jusqu'à )?\d[\d ]*(?:,\d+)?(?: ?(?:à|et) ?\d[\d ]*(?:,\d+)?)? ?"
                        r"(?:€|%|m²|km|min|m|h|ans|mois|jours)(?: à [\d ]+ ?€)?(?: par m²)?$", re.I)


def tableau(bloc, chrono=False):
    """Repère le nombre de colonnes et les cellules qui ne contiennent qu'un chiffre."""
    n = bloc.split("</thead>")[0].count("<th ")

    def cell(m):
        attrs, inner = m.group(1), m.group(2)
        if not CELLULE_NB.match(texte(inner)):
            return m.group(0)
        attrs = attrs.replace('class="', 'class="m-val ') if "class=" in attrs else attrs + ' class="m-val"'
        return "<td%s>%s</td>" % (attrs, inner)

    bloc = re.sub(r"<td([^>]*)>(.*?)</td>", cell, bloc, flags=re.S)
    if n >= 4:
        bloc = empilable(bloc)
    return avec_classe(bloc, "m-table m-table--%d%s" % (n, " m-table--pile" if n >= 4 else ""))


def empilable(bloc):
    """4 colonnes et plus : chaque cellule porte l'intitulé de sa colonne (data-col, affiché par le CSS quand les
    lignes s'empilent sur téléphone). Les rôles gardent le tableau lisible au lecteur d'écran malgré display:block."""
    noms = [html.escape(texte(t)) for t in re.findall(r"<th [^>]*>(.*?)</th>", bloc.split("</thead>")[0], re.S)]

    def ligne(m):
        k = [-1]

        def td(c):
            k[0] += 1
            return '<td role="cell"%s%s>' % (' data-col="%s"' % noms[k[0]] if k[0] else "", c.group(1))
        return re.sub(r"<td([^>]*)>", td, m.group(0))

    tete, corps = bloc.split("</thead>")
    corps = re.sub(r"(?<!\d)(\d{1,2})(?: |&nbsp;|\u00a0)h (\d{2})(?!\d)", r"\1&nbsp;h&nbsp;\2", corps)      # une heure ne se coupe pas
    corps = re.sub(r"<tr>.*?</tr>", ligne, corps, flags=re.S)
    tete = tete.replace("<table>", '<table role="table">').replace("<thead>", '<thead role="rowgroup">')
    tete = tete.replace("<th ", '<th role="columnheader" ')
    bloc = tete + "</thead>" + corps.replace("<tbody>", '<tbody role="rowgroup">')
    return bloc.replace("<tr>", '<tr role="row">')


def est_chronologie(bloc):
    m = re.search(r"<th[^>]*>(.*?)</th>", bloc)
    return bool(m) and texte(m.group(1)).lower() in ("date", "dates", "année", "période")


def chronologie(bloc):
    """Tableau de dates -> chronologie : l'année en grand. Le tableau reste un vrai tableau (rôles ARIA explicites)."""
    def annee(m):
        brut = m.group(1)
        parties = re.split(r"(\d{4}(?:-\d{4})?|[IVX]{2,}e siècle)", brut)
        an = "".join('<span class="%s">%s</span>' % ("an" if k % 2 else "an-mot", p.strip()) + " "
                     for k, p in enumerate(parties) if p.strip()).strip()
        return '<tr role="row"><td role="rowheader" class="m-date%s">%s</td>' % (
            " m-date--long" if re.search(r"\d{4}-\d{4}|siècle", brut) else "", an)

    bloc = re.sub(r"<tr><td[^>]*>(.*?)</td>", annee, bloc)
    bloc = bloc.replace("<thead><tr>", '<thead role="rowgroup"><tr role="row">').replace("<tbody>", '<tbody role="rowgroup">')
    bloc = re.sub(r"<th scope", '<th role="columnheader" scope', bloc)
    bloc = re.sub(r"<td>", '<td role="cell">', bloc)
    bloc = bloc.replace("<table>", '<table role="table">', 1)
    return avec_classe(bloc, "m-chrono")


def paragraphe(p, premier=False, attaque=False):
    t = texte(p)
    if t.startswith("Détail :"):
        return avec_classe(p, "m-detail")
    if t.startswith(("Sources du tableau", "Source :", "Sources :")):
        return avec_classe(p, "m-note")
    if p.startswith("<p><strong>"):
        return avec_classe(p, "m-amorce")
    if attaque and p.startswith("<p>") and mots(p) <= 42 and not t.endswith(":"):
        return avec_classe(p, "m-attaque")
    if premier and len(t) > 220 and p.startswith("<p>") and not p.startswith("<p><") and t[0].isalpha():
        return avec_classe(p, "m-lettrine")
    return p


# ------------------------------------------------------------------------------------- composition
class Page:
    """Un article à composer. `p` : dictionnaire préparé par build_blog.py."""

    def __init__(self, p):
        self.p = p
        self.format = p["format"]
        self.photos = p["photos"]
        self.rang_photo = 0
        self.intro, self.chapitres = [], []
        emprunts = dict(p.get("emprunts") or {})
        for b in p["blocs"]:
            if nature(b) == "h2":
                self.chapitres.append([b])
            elif self.chapitres:
                self.chapitres[-1].append(b)
            else:
                self.intro.append(b)
        for ch in self.chapitres:                              # photo empruntée : après le premier paragraphe du chapitre
            fig = emprunts.get(re.search(r'id="([^"]+)"', ch[0]).group(1))
            if fig:
                k = next((i for i, b in enumerate(ch) if nature(b) == "p" and not texte(b).endswith(":")), 0)
                ch.insert(k + 1, fig)
        for ch in self.chapitres:                              # « pleine » : la photo sort du chapitre et le suit, d'un bord à l'autre
            for i, b in enumerate(ch):
                nom = re.search(r'<img src="[^"]*/([^"/]+)\.\w+"', b) if nature(b) == "photo" else None
                place, pos = self.photos.get(nom.group(1), ("", "")) if nom else ("", "")
                if place == "pleine":
                    fig = b.replace('class="post-figure"', 'class="m-photo m-photo--pleine"', 1)
                    ch[i] = '<div class="m-scene">%s</div>' % (fig.replace("<img ", '<img style="object-position:%s" ' % pos, 1) if pos else fig)
        self.faq = self.sources = ""
        for ch in self.chapitres:
            for b in [x for x in ch if nature(x) == "sources"]:
                self.sources = b
                ch.remove(b)
        fin = self.chapitres[-1] if self.chapitres else []
        if any(nature(b) == "faq" for b in fin) and len(fin) == 2:
            self.chapitres.pop()
            self.faq = ('<div class="m-faq m-cadre">\n%s\n%s\n</div>' % (fin[0], fin[1]))

    # ---- morceaux communs
    def une(self, extra=""):
        p = self.p
        if not p["photo"]:
            return ""
        img = p["photo"] % OUVERTURE_SIZES.get("%s-%s" % (self.format, p["ouverture"]), OUVERTURE_SIZES[self.format]) if "srcset" in p["photo"] else p["photo"]
        style = ' style="object-position:%s"' % p["cadrage"] if p["cadrage"] else ""
        return '<figure class="m-une"><div class="m-une__img">%s</div>%s</figure>' % (img.replace("<img ", "<img%s " % style, 1), p["legende"])

    def h1(self):
        n = len(texte(self.p["titre"]).split(" :")[0])
        taille = "court" if n <= 26 else "moyen" if n <= 42 else "long"
        long_mot = max(len(x) for x in re.split(r"\s+", texte(self.p["titre"]).split(" :")[0]))      # borne le corps du titre sur téléphone
        return '<h1 class="m-h1 m-h1--%s" style="--lm:%d">%s</h1>' % (taille, long_mot, titre_en_deux(self.p["titre"]))

    def rubrique(self):
        return '<p class="m-rubrique">%s</p>' % self.p["rubrique"]

    def meta(self):
        return '<p class="m-meta">%s</p>' % " ".join("<span>%s</span>" % s for s in self.p["meta"])

    def sommaire(self, cls=""):
        if not self.p["sommaire"]:
            return ""
        lis = "\n".join('<li><a href="#%s">%s</a></li>' % (i, t) for i, t in self.p["sommaire"])
        return ('<nav class="m-sommaire %s" aria-labelledby="toc-title"><p class="m-sommaire__titre" id="toc-title">Sommaire</p>\n'
                '<ol>\n%s\n</ol></nav>' % (cls, lis))

    def essentiel(self, chiffres=False):
        """Bloc « L'essentiel » de l'introduction, sorti du flux pour être mis en page par le format."""
        for b in self.intro:
            if nature(b) == "callout" and "callout--key" in b[:60]:
                titre = re.search(r'<p class="callout__title">(.*?)</p>', b, re.S)
                reste = b[titre.end():b.rindex("</div>")].strip()
                lis = items(reste)
                neufs = [detache_chiffre(li) if chiffres and "×" not in li else None for li in lis]
                # un chiffre seul entre deux phrases laisserait un trou : il faut au moins deux points chiffrés de suite
                neufs = [x if x and any(0 <= j < len(lis) and neufs[j] for j in (i - 1, i + 1)) else None for i, x in enumerate(neufs)]
                for li, neuf in zip(lis, neufs):
                    classe = "" if not chiffres else ' class="avec"' if neuf else ' class="sans"'
                    reste = reste.replace(li, cle_definition((neuf or li).replace("<li>", "<li%s>" % classe, 1)), 1)
                return '<aside class="m-essentiel" aria-labelledby="m-ess"><p class="m-essentiel__titre" id="m-ess">%s</p>\n%s\n</aside>' % (titre.group(1), reste)
        return ""

    def intro_textes(self):
        return [b for b in self.intro if not (nature(b) == "callout" and "callout--key" in b[:60])]

    def photo(self, b):
        """Place une photo du texte. Retourne (place, html)."""
        nom = re.search(r'<img src="[^"]*/([^"/]+)\.\w+"', b).group(1)
        w, h = [int(x) for x in re.search(r'width="(\d+)" height="(\d+)"', b).groups()]
        cycle = CYCLES[self.format]
        place, pos = self.photos.get(nom, ("", ""))
        if not place:
            place = "encadree" if h > w else "bande" if w > 2.1 * h else cycle[self.rang_photo % len(cycle)]
        self.rang_photo += 1
        b = b.replace('class="post-figure"', 'class="m-photo m-photo--%s%s"' % (place, " m-photo--debout" if h > w else ""), 1)
        if pos:
            b = b.replace("<img ", '<img style="object-position:%s" ' % pos, 1)
        return place, b

    def bloc(self, b, premier=False):
        n = nature(b)
        if n == "p":
            return paragraphe(b, premier)
        if n in ("ul", "ol"):
            return liste(b)
        if n == "tableau":
            return chronologie(b) if self.format == "recit" and est_chronologie(b) else tableau(b)
        return b

    def corps(self, blocs, lettrine=False, mini=60, ouvre=False):
        """Suite de blocs -> HTML ; une photo « en paire » se range à côté du texte voisin."""
        out, i, premier = [], 0, lettrine
        simple = ("p", "ul", "ol", "h3")
        while i < len(blocs):
            b = blocs[i]
            if nature(b) != "photo":
                out.append((nature(b), paragraphe(b, premier, attaque=ouvre and i == 0) if nature(b) == "p" and len(blocs) > 1 else self.bloc(b, premier)))
                premier = False
                i += 1
                continue
            place, fig = self.photo(b)
            i += 1
            if place not in EN_PAIRE:
                out.append(("photo", fig))
                continue
            suite, k = [], i                                   # texte qui suit
            while k < len(blocs) and nature(blocs[k]) in simple and sum(mots(x) for x in suite) < 170:
                suite.append(blocs[k])
                k += 1
            if suite and nature(blocs[k - 1]) == "h3":
                suite.pop()
                k -= 1
            avant = []                                         # sinon, texte qui précède
            if sum(mots(x) for x in suite) < mini:
                while out and out[-1][0] in ("p", "ul", "ol") and sum(mots(x) for x in avant) < 170:
                    avant.insert(0, out.pop()[1])
            if sum(mots(x) for x in avant) >= mini:
                out.append(("paire", '<div class="m-paire m-paire--%s"><div class="m-paire__texte">%s</div>\n%s</div>' % (place, "\n".join(avant), fig)))
            elif suite:
                out += [("p", x) for x in avant]
                t = "\n".join(self.bloc(x, premier and n == 0) for n, x in enumerate(suite))
                premier = False
                out.append(("paire", '<div class="m-paire m-paire--%s"><div class="m-paire__texte">%s</div>\n%s</div>' % (place, t, fig)))
                i = k
            else:
                out += [("p", x) for x in avant]
                out.append(("photo", fig.replace("m-photo--" + place, "m-photo--bande", 1)))
        return "\n".join(h for _, h in out)

    @staticmethod
    def separe(ch):
        """(titre h2, blocs, bloc d'appel) : l'appel « cta » et la photo « pleine » sortent du chapitre."""
        appels = [avec_classe(b, "m-annonce") for b in ch if nature(b) == "appel"]
        scenes = [b for b in ch if nature(b) == "m-scene"]
        return (ch[0], [b for b in ch[1:] if nature(b) not in ("appel", "m-scene")],
                "\n".join(scenes + ['<div class="m-bande-annonce">%s</div>' % a for a in appels]))

    @staticmethod
    def h2(h, extra=""):
        m = re.match(r'<h2 id="([^"]+)">(.*)</h2>$', h, re.S)
        an = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", texte(m.group(2)))
        return '<h2 id="%s"%s%s>%s</h2>' % (m.group(1), ' data-an="%s"' % an.group(1) if an else "", extra, insecables(m.group(2)))

    def fin(self):
        p = self.p
        src = '<div class="m-sources m-cadre">%s</div>' % self.sources if self.sources else ""
        return "\n".join(x for x in (self.faq, '<div class="m-final">%s\n%s</div>' % (p["appel"], p["note"]), src, p["suite"]) if x)

    # ---- assemblage
    def html(self):
        ouverture, corps = getattr(self, "f_" + self.format)()
        return "\n".join(['    <article class="mag mag--%s mag--ouv-%s%s">' % (self.format, self.p["ouverture"], " mag--contenue" if self.p["largeur"] < PLEIN_CADRE else ""),
                          '      <header class="m-ouv">', ouverture, "      </header>", corps, self.fin(), "    </article>"])

    # ================================================================= les six formats
    def f_recit(self):
        """Récit patrimonial : photo plein cadre, titre géant dessus, chapô en italique, ligne du temps."""
        p, textes = self.p, self.intro_textes()
        ouv = "\n".join([self.une(), '<div class="m-ouv__in m-cadre">', p["fil"], '<div class="m-ouv__bas">', self.rubrique(), self.h1(), "</div></div>"])
        tete = ['<div class="m-tete m-cadre">', '<div class="m-chapo">%s</div>' % (textes[0] if textes else ""),
                '<div class="m-colonnes">%s\n%s</div>' % ("\n".join(textes[1:]), self.meta()),
                self.essentiel(), self.sommaire(), "</div>"]
        chaps = []
        for ch in self.chapitres:
            h, blocs, appel = self.separe(ch)
            chaps.append('<div class="m-chap">\n%s\n%s\n</div>\n%s' % (self.h2(h), self.corps(blocs, lettrine=True, ouvre=True), appel))
        return ouv, "\n".join(tete) + '\n<div class="m-corps m-fildutemps">\n%s\n</div>' % "\n".join(chaps)

    def f_balade(self):
        """Balade : grande photo, titre dans une arche, chiffres du lieu, photos qui débordent d'un côté puis de l'autre."""
        p, textes = self.p, self.intro_textes()
        ouv = "\n".join(['<div class="m-ouv__fil m-cadre">%s</div>' % p["fil"], self.une(),
                         '<div class="m-arche">', self.rubrique(), self.h1(), self.meta(), "</div>"])
        tete = ['<div class="m-tete m-cadre">', '<div class="m-chapo">%s</div>' % "\n".join(textes), self.essentiel(chiffres=True), self.sommaire(), "</div>"]
        chaps = []
        for n, ch in enumerate(self.chapitres):
            h, blocs, appel = self.separe(ch)
            chaps.append('<div class="m-chap%s">\n%s\n%s\n</div>\n%s' % (" m-chap--teinte" if n % 2 else "", self.h2(h), self.sous_parties(blocs), appel))
        return ouv, "\n".join(tete) + '\n<div class="m-corps">\n%s\n</div>' % "\n".join(chaps)

    def sous_parties(self, blocs):
        """Deux ou trois « ### » courts à la suite se répondent en colonnes."""
        parts, cur = [], []
        for b in blocs:
            if nature(b) == "h3":
                parts.append(cur)
                cur = []
            cur.append(b)
        parts.append(cur)
        tete, subs = parts[0], parts[1:]
        # les photos de la dernière partie passent sous les colonnes
        photos = [b for s in subs for b in s if nature(b) == "photo"]
        nus = [[b for b in s if nature(b) != "photo"] for s in subs]
        if 2 <= len(nus) <= 3 and all(all(nature(b) in ("h3", "p", "ul") for b in s) and sum(mots(b) for b in s) < 210 for s in nus):
            cols = "\n".join('<div class="m-col">%s</div>' % "\n".join(self.bloc(b) for b in s) for s in nus)
            return "%s\n<div class=\"m-cols m-cols--%d\">\n%s\n</div>\n%s" % (self.corps(tete), len(nus), cols, self.corps(photos))
        return self.corps(blocs, ouvre=True)

    def f_dossier(self):
        """Dossier pratique : carton de titre posé sur la photo, colonne d'informations, grands repères de chapitre."""
        p, textes = self.p, self.intro_textes()
        ouv = "\n".join(['<div class="m-ouv__fil m-cadre">%s</div>' % p["fil"], self.une(),
                         '<div class="m-carton m-cadre">', '<div class="m-carton__titre">', self.rubrique(), self.h1(), "</div>", self.meta(), "</div>"])
        tete = ['<div class="m-tete m-cadre">', '<div class="m-accroche"><div class="m-chapo">%s</div>\n<div class="m-avis">%s</div></div>' % (
                    textes[0] if textes else "", "\n".join(textes[1:])), self.essentiel(), self.sommaire("m-sommaire--cases"), "</div>"]
        chaps = []
        for ch in self.chapitres:
            h, blocs, appel = self.separe(ch)
            chaps.append('<div class="m-chap">\n<div class="m-rail" aria-hidden="true"></div>\n<div class="m-chap__corps">\n%s\n%s\n</div>\n</div>\n%s'
                         % (self.h2(h), self.corps(blocs, ouvre=True), appel))
        return ouv, "\n".join(tete) + '\n<div class="m-corps">\n%s\n</div>' % "\n".join(chaps)

    def f_chiffres(self):
        """Dossier chiffres : ouverture typographique, chiffres en vedette, sommaire collant, tableaux comme un grand livre."""
        p, textes = self.p, self.intro_textes()
        ouv = "\n".join(['<div class="m-ouv__fil"><div class="m-cadre">%s</div></div>' % p["fil"], '<div class="m-ouv__in m-cadre">', '<div class="m-ouv__titre">', self.rubrique(), self.h1(),
                         '<div class="m-chapo">%s</div>' % (textes[0] if textes else ""), "</div>", self.une(), self.meta(), "</div>"])
        tete = '<div class="m-tete m-cadre">%s</div>' % self.essentiel(chiffres=True)
        chaps = ['<div class="m-avis">%s</div>' % "\n".join(textes[1:])] if textes[1:] else []
        for n, ch in enumerate(self.chapitres):
            h, blocs, appel = self.separe(ch)
            chaps.append('<div class="m-chap%s">\n%s\n%s\n</div>\n%s' % (" m-chap--encart" if n % 3 == 2 else "", self.h2(h), self.notes_en_marge(blocs), appel))
        return ouv, tete + '\n<div class="m-corps m-cadre">\n%s\n<div class="m-chapitres">\n%s\n</div>\n</div>' % (self.sommaire(), "\n".join(chaps))

    def notes_en_marge(self, blocs):
        """Un paragraphe court qui commente un tableau à deux colonnes passe en note, dans la marge du tableau."""
        out, i = [], 0
        tampon = []

        def vide():
            if tampon:
                out.append(self.corps(tampon, ouvre=not out))
                tampon.clear()

        while i < len(blocs):
            b = blocs[i]
            if nature(b) == "tableau" and b.split("</thead>")[0].count("<th ") == 2 and i + 1 < len(blocs) \
                    and nature(blocs[i + 1]) == "p" and mots(blocs[i + 1]) < 110:
                vide()
                out.append('<div class="m-registre">%s\n<div class="m-marge">%s</div></div>' % (tableau(b), blocs[i + 1]))
                i += 2
                continue
            tampon.append(b)
            i += 1
        vide()
        return "\n".join(out)

    def f_comparatif(self):
        """Comparatif : page coupée en deux, les deux solutions se répondent de part et d'autre d'un filet."""
        p, textes = self.p, self.intro_textes()
        ouv = "\n".join(['<div class="m-ouv__gauche">', p["fil"], '<div class="m-ouv__titre">', self.rubrique(), self.h1(), self.meta(), "</div></div>", self.une()])
        tete = ['<div class="m-tete m-cadre">', '<div class="m-chapo">%s</div>' % "\n".join(textes), self.essentiel(), self.sommaire(), "</div>"]
        chaps = []
        for n, ch in enumerate(self.chapitres):
            h, blocs, appel = self.separe(ch)
            corps = self.face_a_face(blocs)
            nu = "m-face" not in corps and "m-table" not in corps                 # texte seul : une bande de couleur sur deux
            chaps.append('<div class="m-chap%s">\n%s\n%s\n</div>\n%s' % (" m-chap--fond-" + "ab"[n // 2 % 2] if nu and n % 2 else "", self.h2(h), corps, appel))
        return ouv, "\n".join(tete) + '\n<div class="m-corps">\n%s\n</div>' % "\n".join(chaps)

    def face_a_face(self, blocs):
        photos = [b for b in blocs if nature(b) == "photo"]
        reste = [b for b in blocs if nature(b) != "photo"]
        natures = [nature(b) for b in reste]
        # a) deux ou trois paragraphes seuls : des colonnes de journal
        if 2 <= len(reste) <= 3 and set(natures) == {"p"} and all(30 <= mots(b) <= 120 for b in reste):
            cols = "\n".join('<div class="m-col">%s</div>' % b for b in reste)
            return "%s\n<div class=\"m-cols m-cols--%d\">\n%s\n</div>" % (self.corps(photos), len(reste), cols)
        # b) deux moitiés : « texte / ### … » ou deux paragraphes qui s'ouvrent en gras
        coupes = [k for k, b in enumerate(reste) if nature(b) == "h3"]
        if not coupes:
            gras = [k for k, b in enumerate(reste) if re.match(r"<p><strong>", b)]
            coupes = gras[1:2] if len(gras) == 2 and gras[0] == 0 else []
        if len(coupes) == 1 and coupes[0] > 0 and set(natures) <= {"p", "ul", "h3"}:
            k = coupes[0]
            cols = "\n".join('<div class="m-camp">%s</div>' % "\n".join(self.bloc(b) for b in part) for part in (reste[:k], reste[k:]))
            a, b = sum(mots(x) for x in reste[:k]), sum(mots(x) for x in reste[k:])
            inegal = " m-face--inegale" if max(a, b) > 1.8 * max(1, min(a, b)) else ""      # le côté court suit la lecture
            return "%s\n<div class=\"m-face%s\">\n%s\n</div>" % (self.corps(photos), inegal, cols)
        return self.corps(blocs, ouvre=True)

    def f_repertoire(self):
        """Répertoire : ouverture sombre et centrée, très grands noms de rubrique, une entrée par définition."""
        p, textes = self.p, self.intro_textes()
        ouv = "\n".join(['<div class="m-ouv__in m-cadre">', p["fil"], self.rubrique(), self.h1(),
                         '<div class="m-chapo">%s</div>' % (textes[0] if textes else ""), self.meta(), "</div>", self.une()])
        tete = ['<div class="m-tete m-cadre">', '<div class="m-avis">%s</div>' % "\n".join(textes[1:]), self.essentiel(), self.sommaire(), "</div>"]
        chaps = []
        for n, ch in enumerate(self.chapitres):
            h, blocs, appel = self.separe(ch)
            h = re.sub(r"^(<h2[^>]*>)(.*)</h2>$", lambda m: "%s%s</h2>" % (m.group(1), titre_en_deux(m.group(2))), self.h2(h), flags=re.S)
            entrees, tete_ch = [], []
            for b in blocs:
                if nature(b) == "h3":
                    entrees.append([b])
                elif entrees:
                    entrees[-1].append(b)
                else:
                    tete_ch.append(b)
            if len(entrees) >= 3:
                corps = '%s\n<div class="m-entrees">\n%s\n</div>' % (self.corps(tete_ch), "\n".join(
                    '<div class="m-entree">%s\n<div class="m-entree__def">%s</div></div>' % (e[0], self.corps(e[1:])) for e in entrees))
            else:
                corps = self.corps(blocs, ouvre=True)
                if len(blocs) >= 3 and {nature(b) for b in blocs} <= {"p", "ul"} and sum(mots(b) for b in blocs) > 150:
                    corps = '<div class="m-journal">%s</div>' % corps
            chaps.append('<div class="m-chap m-chap--%s"><div class="m-cadre">\n%s\n<div class="m-chap__corps">%s</div>\n</div></div>\n%s' % ("pair" if n % 2 else "impair", h, corps, appel))
        return ouv, "\n".join(tete) + '\n<div class="m-corps">\n%s\n</div>' % "\n".join(chaps)
