#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Versionnage des feuilles de style et des scripts : une empreinte du contenu dans l'adresse.

Pourquoi : un fichier dont l'adresse change dès que son contenu change peut être gardé un an par le navigateur
(« Cache-Control: public, max-age=31536000, immutable », règle /v/* de _headers) : plus aucune requête de
revalidation à chaque page vue, et jamais de CSS ou de JS périmé après une mise en ligne.

Ce que fait le script, pour chaque fichier de ASSETS (à la racine du dépôt, ex. style.min.css) :
  1. calcule l'empreinte sha256 de son contenu (10 premiers caractères hexadécimaux) ;
  2. en écrit une copie à l'identique dans v/<empreinte>/<nom> (ex. v/3f2a1b9c0d/style.min.css) ;
  3. remplace, dans toutes les pages .html (racine et blog/), les adresses « /<nom> » ou « /v/<ancienne>/<nom> »
     par « /v/<empreinte>/<nom> » ;
  4. supprime les anciennes copies de v/ qui ne sont plus référencées.
Les fichiers d'origine (style.min.css, main.min.js…) restent la source à modifier : on ne touche JAMAIS à v/ à la main.

    python3 tools/version_assets.py           met à jour v/ et les pages
    python3 tools/version_assets.py --check   ne modifie rien ; code retour 1 si quelque chose n'est pas à jour

À relancer après toute modification d'un de ces fichiers (après tools/minify.py, après la reconstruction de la vue 3D,
après une retouche de style.min.css ou de blog.css), AVANT sync_datemodified.py, build_blog.py et build_llms.py.
build_blog.py utilise asset_url() pour l'adresse de blog.css et reprend les autres adresses dans index.html.

Python 3.9, bibliothèque standard uniquement.
"""
import argparse
import glob
import hashlib
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Fichiers versionnés (chemins depuis la racine du site). Les sources non minifiées (style.css, main.js…) ne sont pas
# servies (.assetsignore) et n'ont donc pas à figurer ici.
ASSETS = (
    "style.min.css",
    "blog.css",
    "magazine.css",
    "main.min.js",
    "consent.min.js",
    "animations.min.js",
    "lots-3d.js",
    "lotissement-3d-config.js",
    "lotissement-3d.min.js",
)
VDIR = "v"
HASH_LEN = 10


def digest(root, name):
    with open(os.path.join(root, name), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:HASH_LEN]


def asset_url(name, root=ROOT):
    """Adresse versionnée d'un fichier de ASSETS, ex. asset_url("blog.css") -> "/v/3f2a1b9c0d/blog.css"."""
    return "/%s/%s/%s" % (VDIR, digest(root, name), name)


def pages(root):
    return sorted(glob.glob(os.path.join(root, "*.html")) +
                  glob.glob(os.path.join(root, "blog", "**", "*.html"), recursive=True))


def ref_re(name):
    # « ="/style.min.css" » ou « ="/v/<empreinte>/style.min.css" », dans un attribut href ou src (guillemets doubles)
    return re.compile(r'((?:href|src)=")(?:/%s/[0-9a-f]+)?/%s(")' % (VDIR, re.escape(name)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="contrôle seulement (n'écrit rien)")
    ap.add_argument("--root", default=ROOT, help="racine du dépôt (tests)")
    args = ap.parse_args()
    root = os.path.abspath(args.root)

    wanted = {}          # chemin relatif de la copie -> nom d'origine
    urls = {}
    for name in ASSETS:
        if not os.path.isfile(os.path.join(root, name)):
            print("ERREUR : %s introuvable" % name)
            return 1
        url = asset_url(name, root)
        urls[name] = url
        wanted[url.lstrip("/")] = name

    problems = 0
    # 1-2. copies versionnées
    for rel, name in sorted(wanted.items()):
        dst = os.path.join(root, rel)
        src = os.path.join(root, name)
        same = os.path.isfile(dst) and open(dst, "rb").read() == open(src, "rb").read()
        if same:
            continue
        problems += 1
        if args.check:
            print("PÉRIMÉ   %s (copie absente ou différente)" % rel)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            print("écrit    %s" % rel)

    # 3. références dans les pages
    for path in pages(root):
        text = open(path, encoding="utf-8").read()
        new = text
        for name, url in urls.items():
            new = ref_re(name).sub(lambda m, u=url: m.group(1) + u + m.group(2), new)
        if new != text:
            problems += 1
            rel = os.path.relpath(path, root)
            if args.check:
                print("PÉRIMÉ   %s (adresse non versionnée ou ancienne empreinte)" % rel)
            else:
                with open(path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(new)
                print("modifié  %s" % rel)

    # 4. anciennes copies
    vroot = os.path.join(root, VDIR)
    if os.path.isdir(vroot):
        for dirpath, dirnames, filenames in os.walk(vroot, topdown=False):
            for fn in filenames:
                rel = os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, "/")
                if rel not in wanted:
                    problems += 1
                    if args.check:
                        print("EN TROP  %s" % rel)
                    else:
                        os.remove(os.path.join(dirpath, fn))
                        print("supprimé %s" % rel)
            if not args.check and dirpath != vroot and not os.listdir(dirpath):
                os.rmdir(dirpath)

    if args.check:
        print("Versionnage : %s" % ("à jour" if not problems else "%d écart(s) : lancez python3 tools/version_assets.py" % problems))
        return 1 if problems else 0
    print("Versionnage : %s" % ("rien à changer" if not problems else "%d mise(s) à jour" % problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
