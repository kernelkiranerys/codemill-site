from datetime import date


BLOG_POSTS = [
    {
        'slug': 'building-foodpal-part-1',
        'title': 'Building FoodPal — Part 1: AI scaffolds a privacy tracker',
        'category': 'Build',
        'excerpt': 'Using AI coding tools to build a privacy-first fitness tracker — no Google libraries, no telemetry, all on-device. In part one, we scaffold the entire app in Kotlin and Jetpack Compose.',
        'date': date(2026, 8, 11),
        'tags': ['FoodPal', 'Android', 'Kotlin', 'Open Code', 'AI Coding'],
    },
    {
        'slug': 'building-foodpal-part-2',
        'title': 'Building FoodPal — Part 2: Live on device',
        'category': 'Build',
        'excerpt': 'FoodPal is on a phone. The dashboard, food logging, custom foods, and macro tracking all work — built in under an hour with AI assistance. We demo it live and find what\u2019s missing.',
        'date': date(2026, 8, 13),
        'category_color': 'accent',
        'tags': ['FoodPal', 'Android', 'Kotlin', 'Open Code', 'AI Coding'],
    },
    {
        'slug': 'revolut-blocks-grapheneos',
        'title': 'Revolut blocks GrapheneOS users',
        'category': 'Privacy',
        'excerpt': 'Revolut has started blocking GrapheneOS users from logging in, hiding behind Google\u2019s Play Integrity API in the name of security. But the security argument doesn\u2019t hold up.',
        'date': date(2026, 8, 14),
        'tags': ['GrapheneOS', 'Privacy', 'Android', 'Play Integrity'],
    },
    {
        'slug': 'grapheneos-airport-duress-wipe',
        'title': 'GrapheneOS duress wipe at Atlanta airport',
        'category': 'Privacy',
        'excerpt': 'A GrapheneOS user wiped his phone with a duress PIN at airport customs. Now the DOJ wants to prosecute him for destroying property. The first case of its kind in the US.',
        'date': date(2026, 8, 15),
        'tags': ['GrapheneOS', 'Privacy', 'Legal', 'Cellebrite'],
    },
    {
        'slug': 'age-verification-linux-distros',
        'title': 'Age verification hits Linux distributions',
        'category': 'Privacy',
        'excerpt': 'Age verification laws are pressure-testing every operating system. GrapheneOS refused. Windows rolled over. systemd quietly merged support. The Linux ecosystem\u2019s response is all over the map.',
        'date': date(2026, 8, 16),
        'tags': ['GrapheneOS', 'Linux', 'Age Verification', 'systemd', 'NixOS'],
    },
    {
        'slug': 'google-play-integrity-age-signals',
        'title': 'Google expands Play Integrity age signals worldwide',
        'category': 'Privacy',
        'excerpt': 'Google says it\u2019s \u201con record against\u201d age verification laws while simultaneously shipping the API that enforces them worldwide. It\u2019s a dog whistle in both directions.',
        'date': date(2026, 8, 17),
        'tags': ['Google', 'Privacy', 'Age Verification', 'Android'],
    },
]
