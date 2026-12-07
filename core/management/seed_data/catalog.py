GENRES = {
    'Fantasy': 'Imaginary worlds, quests and magic.',
    'Science Fiction': 'Speculative stories about science, technology and the future.',
    'Classic': 'Books that have stayed relevant for generations.',
    'Dystopian': 'Warnings about societies gone wrong.',
    'Mystery': 'Puzzles, detectives and unexpected twists.',
    'Historical': 'Stories rooted in a real period of the past.',
    'Non-fiction': 'Real events, ideas and people.',
    'Romance': 'Stories driven by relationships and feelings.',
    'Gothic': 'Dark atmospheres, secrets and the supernatural.',
}

AUTHORS = {
    'J. R. R. Tolkien': ('1892-01-03', 'English writer and philologist who built the richly detailed world of Middle-earth.'),
    'George Orwell': ('1903-06-25', 'English novelist and essayist known for sharp writing about power and language.'),
    'Jane Austen': ('1775-12-16', 'English novelist whose witty stories examine marriage, class and manners.'),
    'Harper Lee': ('1926-04-28', 'American novelist from Alabama, best remembered for a story about justice and childhood.'),
    'Frank Herbert': ('1920-10-08', 'American author who wrote the epic desert-planet saga Dune.'),
    'F. Scott Fitzgerald': ('1896-09-24', 'American writer who captured the glitter and emptiness of the Jazz Age.'),
    'Aldous Huxley': ('1894-07-26', 'English writer and thinker, author of a famous satire on a engineered society.'),
    'Ray Bradbury': ('1920-08-22', 'American author who mixed science fiction, fantasy and poetic prose.'),
    'Mary Shelley': ('1797-08-30', 'English novelist who created one of literature\'s most famous creatures.'),
    'J. D. Salinger': ('1919-01-01', 'American author known for his honest, voice-driven stories of adolescence.'),
    'Agatha Christie': ('1890-09-15', 'English crime writer, the best-selling novelist of all time.'),
    'Charlotte Bronte': ('1816-04-21', 'English novelist whose heroines insist on independence and dignity.'),
    'Fyodor Dostoevsky': ('1821-11-11', 'Russian novelist exploring guilt, faith and the human mind.'),
    'Umberto Eco': ('1932-01-05', 'Italian scholar and novelist who blended semiotics with detective plots.'),
    'Yuval Noah Harari': ('1976-02-24', 'Israeli historian who writes broad, accessible histories of humankind.'),
    'Isaac Asimov': ('1920-01-02', 'American writer and biochemist, a giant of classic science fiction.'),
}

BOOKS = [
    {
        'slug': 'the-hobbit', 'title': 'The Hobbit', 'authors': ['J. R. R. Tolkien'], 'genres': ['Fantasy', 'Classic'],
        'year': 1937, 'pages': 310, 'isbn': '9780547928227',
        'description': 'A comfort-loving hobbit is swept into a dragon-guarded treasure hunt with a band of dwarves and a wandering wizard.',
    },
    {
        'slug': '1984', 'title': 'Nineteen Eighty-Four', 'authors': ['George Orwell'], 'genres': ['Dystopian', 'Classic'],
        'year': 1949, 'pages': 328, 'isbn': '9780451524935',
        'description': 'In a state that watches everything and rewrites the past, one clerk dares to think for himself.',
    },
    {
        'slug': 'pride-and-prejudice', 'title': 'Pride and Prejudice', 'authors': ['Jane Austen'], 'genres': ['Romance', 'Classic'],
        'year': 1813, 'pages': 279, 'isbn': '9780141439518',
        'description': 'Elizabeth Bennet and the proud Mr Darcy must overcome first impressions, family embarrassments and their own certainty.',
    },
    {
        'slug': 'to-kill-a-mockingbird', 'title': 'To Kill a Mockingbird', 'authors': ['Harper Lee'], 'genres': ['Classic', 'Historical'],
        'year': 1960, 'pages': 336, 'isbn': '9780061120084',
        'description': 'A young girl in the American South watches her lawyer father defend a man everyone has already judged.',
    },
    {
        'slug': 'dune', 'title': 'Dune', 'authors': ['Frank Herbert'], 'genres': ['Science Fiction'],
        'year': 1965, 'pages': 688, 'isbn': '9780441013593',
        'description': 'On the desert planet Arrakis, the heir of a noble house is drawn into a struggle over the most valuable substance in the universe.',
    },
    {
        'slug': 'the-great-gatsby', 'title': 'The Great Gatsby', 'authors': ['F. Scott Fitzgerald'], 'genres': ['Classic', 'Historical'],
        'year': 1925, 'pages': 180, 'isbn': '9780743273565',
        'description': 'A mysterious millionaire throws lavish parties on Long Island in the hope of winning back a lost love.',
    },
    {
        'slug': 'brave-new-world', 'title': 'Brave New World', 'authors': ['Aldous Huxley'], 'genres': ['Dystopian', 'Science Fiction'],
        'year': 1932, 'pages': 288, 'isbn': '9780060850524',
        'description': 'A future of comfort, conditioning and engineered happiness is questioned by an outsider raised beyond it.',
    },
    {
        'slug': 'fahrenheit-451', 'title': 'Fahrenheit 451', 'authors': ['Ray Bradbury'], 'genres': ['Dystopian', 'Science Fiction'],
        'year': 1953, 'pages': 249, 'isbn': '9781451673319',
        'description': 'In a society that burns books, a fireman begins to wonder what he is destroying.',
    },
    {
        'slug': 'frankenstein', 'title': 'Frankenstein', 'authors': ['Mary Shelley'], 'genres': ['Gothic', 'Classic', 'Science Fiction'],
        'year': 1818, 'pages': 280, 'isbn': '9780486282114',
        'description': 'A young scientist brings a creature to life and then runs from the consequences.',
    },
    {
        'slug': 'the-catcher-in-the-rye', 'title': 'The Catcher in the Rye', 'authors': ['J. D. Salinger'], 'genres': ['Classic'],
        'year': 1951, 'pages': 277, 'isbn': '9780316769488',
        'description': 'Holden Caulfield wanders New York for a few days after leaving school, telling his story in an unmistakable voice.',
    },
    {
        'slug': 'murder-on-the-orient-express', 'title': 'Murder on the Orient Express', 'authors': ['Agatha Christie'], 'genres': ['Mystery', 'Classic'],
        'year': 1934, 'pages': 274, 'isbn': '9780062693662',
        'description': 'A snowbound train, a locked-compartment murder and a detective who must sort truth from twelve stories.',
    },
    {
        'slug': 'jane-eyre', 'title': 'Jane Eyre', 'authors': ['Charlotte Bronte'], 'genres': ['Gothic', 'Romance', 'Classic'],
        'year': 1847, 'pages': 532, 'isbn': '9780141441146',
        'description': 'An orphaned governess finds love and a dark secret at Thornfield Hall, and refuses to give up her self-respect.',
    },
    {
        'slug': 'crime-and-punishment', 'title': 'Crime and Punishment', 'authors': ['Fyodor Dostoevsky'], 'genres': ['Classic', 'Historical'],
        'year': 1866, 'pages': 671, 'isbn': '9780679734505',
        'description': 'A poor student in St Petersburg commits a crime he thinks is justified and is slowly undone by his conscience.',
    },
    {
        'slug': 'the-name-of-the-rose', 'title': 'The Name of the Rose', 'authors': ['Umberto Eco'], 'genres': ['Mystery', 'Historical'],
        'year': 1980, 'pages': 536, 'isbn': '9780156001311',
        'description': 'A Franciscan friar investigates a series of deaths in a remote medieval abbey full of forbidden books.',
    },
    {
        'slug': 'sapiens', 'title': 'Sapiens: A Brief History of Humankind', 'authors': ['Yuval Noah Harari'], 'genres': ['Non-fiction', 'Historical'],
        'year': 2011, 'pages': 464, 'isbn': '9780062316110',
        'description': 'A sweeping look at how one species of ape came to dominate the planet, from the cognitive revolution to today.',
    },
    {
        'slug': 'foundation', 'title': 'Foundation', 'authors': ['Isaac Asimov'], 'genres': ['Science Fiction', 'Classic'],
        'year': 1951, 'pages': 255, 'isbn': '9780553293357',
        'description': 'As a galactic empire declines, a mathematician plans to shorten the coming dark age by preserving human knowledge.',
    },
]

USERS = [
    {'username': 'anna', 'first_name': 'Anna', 'last_name': 'Petrova', 'city': 'Sofia', 'favorite_genre': 'Classic', 'bio': 'I read on the tram and argue about endings with my friends.'},
    {'username': 'boris', 'first_name': 'Boris', 'last_name': 'Ivanov', 'city': 'Plovdiv', 'favorite_genre': 'Science Fiction', 'bio': 'Space operas, dystopias and strong coffee.'},
    {'username': 'clara', 'first_name': 'Clara', 'last_name': 'Georgieva', 'city': 'Varna', 'favorite_genre': 'Mystery', 'bio': 'Detective stories by the sea.'},
    {'username': 'dimitar', 'first_name': 'Dimitar', 'last_name': 'Todorov', 'city': 'Burgas', 'favorite_genre': 'Fantasy', 'bio': 'Always halfway through three books.'},
]

STAFF = [
    {'username': 'admin', 'first_name': 'Site', 'last_name': 'Admin', 'role': 'admin'},
    {'username': 'moderator', 'first_name': 'Mila', 'last_name': 'Moderator', 'role': 'moderator'},
    {'username': 'librarian', 'first_name': 'Luka', 'last_name': 'Librarian', 'role': 'librarian'},
]

REVIEWS = [
    ('anna', 'the-hobbit', 5, 'A perfect first adventure', 'Warm, funny and exciting. Bilbo is the kind of reluctant hero you cannot help rooting for.'),
    ('dimitar', 'the-hobbit', 5, 'Where it all began', 'I reread it every winter. The riddles in the dark are still my favourite chapter.'),
    ('boris', 'the-hobbit', 4, 'Charming and quick', 'Lighter than I expected, with a lovely narrator voice. The ending feels a little rushed.'),
    ('boris', '1984', 5, 'Still unsettling', 'It reads like a warning that keeps getting more relevant. The last chapters stayed with me for days.'),
    ('anna', '1984', 4, 'Bleak but important', 'Hard to enjoy and impossible to forget. The ideas about language are the strongest part.'),
    ('clara', '1984', 4, 'A grim classic', 'Slow in places, but the atmosphere of constant watching is built brilliantly.'),
    ('anna', 'pride-and-prejudice', 5, 'Sharp and delightful', 'The dialogue sparkles and every family dinner is a small comedy of manners.'),
    ('clara', 'pride-and-prejudice', 4, 'Better than the reputation', 'I expected a slow romance and found a very funny social satire.'),
    ('clara', 'to-kill-a-mockingbird', 5, 'Moving and fair', 'Told through a child\'s eyes, which makes the injustice even harder to watch.'),
    ('dimitar', 'to-kill-a-mockingbird', 4, 'A lesson in empathy', 'Atticus is almost too good, but the story earns its emotion.'),
    ('boris', 'dune', 5, 'Huge in every sense', 'Politics, ecology and prophecy woven together. The world-building is unmatched.'),
    ('dimitar', 'dune', 4, 'Dense but rewarding', 'The first hundred pages are demanding, then it grabs you and does not let go.'),
    ('anna', 'dune', 3, 'Impressive, not easy', 'I admired it more than I loved it. Too many invented terms for me.'),
    ('anna', 'the-great-gatsby', 4, 'Short and beautiful', 'Every sentence feels polished. The ending is quietly devastating.'),
    ('clara', 'the-great-gatsby', 3, 'Style over heart', 'Gorgeous prose, but I never fully connected with the characters.'),
    ('boris', 'brave-new-world', 4, 'Smart and strange', 'Perhaps more convincing today than the grim dystopias. A great book club discussion starter.'),
    ('dimitar', 'brave-new-world', 4, 'Comfort as control', 'The idea that people could be happily controlled is chilling.'),
    ('boris', 'fahrenheit-451', 5, 'Beautifully written', 'A short book that feels like poetry in places. I finished it in one sitting.'),
    ('anna', 'fahrenheit-451', 4, 'Quick and powerful', 'The message about attention and screens aged remarkably well.'),
    ('clara', 'frankenstein', 4, 'Not what I expected', 'The creature is far more thoughtful than the pop-culture monster. Sad and surprising.'),
    ('dimitar', 'frankenstein', 5, 'A true original', 'Written by a teenager and still one of the best novels about responsibility.'),
    ('anna', 'the-catcher-in-the-rye', 3, 'A voice you either like or not', 'Honest and funny at first, repetitive later. Still worth reading once.'),
    ('clara', 'murder-on-the-orient-express', 5, 'The perfect puzzle', 'I guessed wrong three times and loved every twist. The solution is brilliant.'),
    ('boris', 'murder-on-the-orient-express', 4, 'Clever and cosy', 'A neat closed-circle mystery that is also very readable.'),
    ('anna', 'jane-eyre', 5, 'My favourite heroine', 'Fierce, independent and moral without being boring. The gothic mood is a bonus.'),
    ('clara', 'jane-eyre', 4, 'Romantic and dark', 'The first half is stronger than the second, but the mystery at Thornfield is excellent.'),
    ('dimitar', 'crime-and-punishment', 5, 'A psychological masterpiece', 'You live inside a guilty mind. Intense, long and totally worth it.'),
    ('boris', 'the-name-of-the-rose', 4, 'A library full of secrets', 'Part detective story, part history lesson. Heavy going, but unforgettable.'),
    ('clara', 'the-name-of-the-rose', 5, 'Mystery for patient readers', 'The abbey setting is superb and the final chapters are a reward.'),
    ('boris', 'sapiens', 4, 'Big ideas, readable style', 'Some claims are debatable, but it makes you rethink a lot of things.'),
    ('dimitar', 'sapiens', 3, 'Thought-provoking but sweeping', 'Entertaining overview, though it simplifies a great deal.'),
    ('boris', 'foundation', 4, 'Ideas over action', 'A book of big concepts and clever twists. Characters are secondary.'),
    ('dimitar', 'foundation', 4, 'The classic that built a genre', 'The scale of time is dizzying. A must for science fiction fans.'),
]

READING_LISTS = {
    'anna': [('dune', 'want', None, ''), ('jane-eyre', 'read', -30, 'Reread it, still great.'), ('1984', 'read', -75, ''), ('the-hobbit', 'read', -120, '')],
    'boris': [('foundation', 'reading', None, 'Halfway through'), ('dune', 'read', -60, 'Loved it'), ('sapiens', 'want', None, ''), ('fahrenheit-451', 'read', -20, '')],
    'clara': [('the-name-of-the-rose', 'reading', None, ''), ('murder-on-the-orient-express', 'read', -45, 'Perfect puzzle'), ('frankenstein', 'want', None, '')],
    'dimitar': [('crime-and-punishment', 'read', -15, 'Intense'), ('the-hobbit', 'read', -200, ''), ('brave-new-world', 'reading', None, ''), ('the-catcher-in-the-rye', 'want', None, '')],
}

CLUBS = [
    {
        'name': 'Sofia Classics Circle',
        'description': 'We read one classic a month and meet to talk about it over tea. Newcomers are very welcome.',
        'owner': 'anna', 'private': False,
        'members': ['clara', 'dimitar', 'moderator'],
        'pending': ['boris'],
        'books': ['pride-and-prejudice', 'jane-eyre', 'the-great-gatsby', 'crime-and-punishment', 'to-kill-a-mockingbird'],
        'meetings': [
            {'title': 'Discussion: Jane Eyre', 'book': 'jane-eyre', 'days': 6, 'hour': 18, 'location': 'Central Library, reading room', 'description': 'Bring your favourite quote.'},
            {'title': 'Open evening: what to read next', 'book': None, 'days': 21, 'hour': 18, 'location': 'Cafe Literatura', 'description': 'Informal chat and the results of the poll.'},
            {'title': 'Discussion: The Great Gatsby', 'book': 'the-great-gatsby', 'days': -14, 'hour': 18, 'location': 'Central Library, reading room', 'description': 'A look back at the Jazz Age.'},
        ],
        'polls': [
            {'question': 'Which classic should we read in January?', 'days_open': 10, 'options': ['pride-and-prejudice', 'crime-and-punishment', 'to-kill-a-mockingbird'], 'votes': {'clara': 1, 'dimitar': 2, 'moderator': 2}},
            {'question': 'Our autumn pick', 'days_open': -20, 'closed': True, 'options': ['the-great-gatsby', 'jane-eyre'], 'votes': {'clara': 0, 'dimitar': 1, 'moderator': 1}},
        ],
    },
    {
        'name': 'Beyond the Stars',
        'description': 'A club for science fiction fans: space opera, dystopias and big ideas. We meet online.',
        'owner': 'boris', 'private': False,
        'members': ['dimitar', 'anna'],
        'pending': [],
        'books': ['dune', 'foundation', 'brave-new-world', 'fahrenheit-451', '1984'],
        'meetings': [
            {'title': 'Online talk: Foundation', 'book': 'foundation', 'days': 3, 'hour': 20, 'location': '', 'online_link': 'https://meet.example.com/beyond-the-stars', 'description': 'Spoilers allowed after the first half hour.'},
        ],
        'polls': [
            {'question': 'Next read: pick a dystopia', 'days_open': 7, 'options': ['brave-new-world', 'fahrenheit-451', '1984'], 'votes': {'dimitar': 1, 'anna': 2}},
        ],
    },
    {
        'name': 'Crime and Cocoa',
        'description': 'Mysteries, detectives and hot chocolate. Our members only, ask the owner to join.',
        'owner': 'clara', 'private': True,
        'members': ['anna'],
        'pending': ['dimitar'],
        'books': ['murder-on-the-orient-express', 'the-name-of-the-rose'],
        'meetings': [
            {'title': 'Whodunit night', 'book': 'murder-on-the-orient-express', 'days': 10, 'hour': 19, 'location': 'Clara\'s living room', 'description': 'Everyone brings a theory.'},
        ],
        'polls': [],
    },
]
