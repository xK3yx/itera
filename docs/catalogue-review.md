# Catalogue review

Approved by the owner on 2026-12-16, with electrical and mechanical engineering changed to "sometimes". Built from each course's public pages; `uv run python -m app.catalogue.check` reported 374 links, 0 dead on 2026-12-16.

## Courses

| Course | Institution | Level | Units | Problem sets | Hours (estimate) | Before you start | Why |
|---|---|---|---|---|---|---|---|
| [CS50's Introduction to Programming with Python](https://cs50.harvard.edu/python/) | Harvard University | beginner | 10 | 9 | 80 | - | The usual free first Python course; every week has a problem set |
| [CS50x Introduction to Computer Science](https://cs50.harvard.edu/x/) | Harvard University | beginner | 10 | 10 | 100 | - | Broad introduction to computer science |
| [CS50's Web Programming with Python and JavaScript](https://cs50.harvard.edu/web/) | Harvard University | intermediate | 9 | 5 | 108 | cs50x | Web development with projects |
| [CS50's Introduction to Artificial Intelligence with Python](https://cs50.harvard.edu/ai/) | Harvard University | intermediate | 7 | 7 | 84 | cs50p | Covers AI and machine learning with projects |
| [Single Variable Calculus](https://ocw.mit.edu/courses/18-01sc-single-variable-calculus-fall-2010/) | Massachusetts Institute of Technology | intermediate | 13 | 5 | 130 | - | Self-study version of MIT calculus, with exams |
| [Linear Algebra](https://ocw.mit.edu/courses/18-06sc-linear-algebra-fall-2011/) | Massachusetts Institute of Technology | intermediate | 32 | 31 | 128 | - | Strang's linear algebra; problems for each session |
| [Introduction to Probability](https://ocw.mit.edu/courses/res-6-012-introduction-to-probability-spring-2018/) | Massachusetts Institute of Technology | intermediate | 26 | 0 | 130 | mit-18.01sc | **Swapped in for Harvard Stat 110**, whose site refuses the link checker (403) |
| [Listening to Music](https://oyc.yale.edu/music) | Yale University | beginner | 23 | 0 | 69 | - | Music, with one stable page per lecture |
| [Learning Chinese: A Foundation Course in Mandarin](https://ocw.mit.edu/courses/res-21g-003-learning-chinese-a-foundation-course-in-mandarin-spring-2011/) | Massachusetts Institute of Technology | beginner | 12 | 0 | 144 | - | **Chinese chosen over Spanish**: MIT's Spanish I has no unit pages |
| [Financial Markets](https://oyc.yale.edu/economics/econ-252) | Yale University | beginner | 23 | 6 | 69 | - | Finance, from the 2011 recording |
| [Introduction to Financial and Managerial Accounting](https://ocw.mit.edu/courses/15-501-introduction-to-financial-and-managerial-accounting-spring-2004/) | Massachusetts Institute of Technology | beginner | 19 | 0 | 57 | - | **The number is 15.501, not 15.516** (that address is a 404) |
| [Writing and Reading Short Stories](https://ocw.mit.edu/courses/21w-755-writing-and-reading-short-stories-spring-2012/) | Massachusetts Institute of Technology | beginner | 21 | 2 | 63 | - | Craft of the short story, one set of notes per class |
| [Fundamentals of Physics I](https://oyc.yale.edu/physics/phys-200) | Yale University | intermediate | 24 | 23 | 120 | - | Physics, with problem sets |

13 courses, 229 units.

## What each course is matched by

| Course | Tags | Also matches | Books from the syllabus |
|---|---|---|---|
| cs50p | python, programming | py, python programming | - |
| cs50x | computer science, programming | cs50, introduction to computer science | - |
| cs50w | web development, web programming | web dev, full stack development | - |
| cs50ai | artificial intelligence, machine learning | ai | - |
| mit-18.01sc | calculus | single variable calculus, differential calculus, integral calculus | - |
| mit-18.06sc | linear algebra | matrices, matrix algebra | Introduction to Linear Algebra (Gilbert Strang) |
| mit-res6-012 | probability | probability theory | - |
| yale-musi-112 | music appreciation, classical music | listening to music, western music history | Listening to Music (Craig Wright) |
| mit-res21g-003 | chinese, mandarin | mandarin chinese, chinese language | - |
| yale-econ-252 | finance, financial markets | capital markets | Foundations of Financial Markets and Institutions (Frank Fabozzi); Finance and the Good Society (Robert Shiller) |
| mit-15.501 | accounting, financial accounting | bookkeeping, managerial accounting | Financial Accounting in an Economic Context (Jamie Pratt) |
| mit-21w-755 | creative writing, fiction writing | short story writing, writing short stories | The Art of the Short Story (Dana Gioia) |
| yale-phys-200 | physics | mechanics, newtonian mechanics | Physics with Modern Physics for Scientists and Engineers (Richard Wolfson) |

## Rules I couldn't meet, or bent

- **Hours are my estimates.** The course pages mostly don't state hours per unit.
- **Key points are my summaries** of each unit's topic list or overview. For probability, writing and some accounting units there is only a title (accounting titles come from the PDF's first page).
- **Problem sets are missing** for probability, music, Chinese and accounting: none found on unit pages.
- **Some unit pages are not lecture videos.** Probability links to annotated slides, accounting and writing to lecture-note pages, Chinese to each unit's textbook chapter.
- **Music's course page is blocked (403)**, so the course link is Open Yale's music page. Its lectures work.
- **Spanish is not covered**, so it will be a generated pathway.
- **Left out:** CS50x week 10 (no teaching content), writing's workshop guide, accounting's three exam reviews.
- **Old material:** accounting is from 2004, several others from 2006 to 2012.

## Practice platforms

| Platform | Picked by |
|---|---|
| [Exercism Python track](https://exercism.org/tracks/python) | python, programming |
| [Exercism C track](https://exercism.org/tracks/c) | c programming |
| [Exercism JavaScript track](https://exercism.org/tracks/javascript) | javascript |
| [Frontend Mentor challenges](https://www.frontendmentor.io/challenges) | html, css, web development |
| [Codewars](https://www.codewars.com/) | programming, algorithms |
| [freeCodeCamp Data Analysis with Python](https://www.freecodecamp.org/learn/data-analysis-with-python/) | data analyst, data analysis, data science, pandas |
| [SQLBolt interactive lessons](https://sqlbolt.com/) | sql |
| [Project Euler](https://projecteuler.net/archives) | maths, algorithms |
| [Khan Academy Calculus](https://www.khanacademy.org/math/calculus-1) | calculus, derivatives, integrals |
| [Khan Academy Linear Algebra](https://www.khanacademy.org/math/linear-algebra) | linear algebra, matrices |
| [Khan Academy Statistics and Probability](https://www.khanacademy.org/math/statistics-probability) | statistics, probability |
| [Khan Academy Physics](https://www.khanacademy.org/science/physics) | physics, mechanics |
| [musictheory.net exercises](https://www.musictheory.net/exercises) | music theory, music |

Kaggle Learn was dropped: it answers 404 to the checker. freeCodeCamp and SQLBolt replace it. Khan Academy shows a bot check to the checker even for made-up addresses, so its four links are **not really verified**.

## Formal routes

Sources are O*NET OnLine (US). Each code's page title was checked against the occupation; the ladders and naming notes are **my summaries and need your eye**, especially outside the US.

| Skill | Needs a licence or training? | Ladder | Naming notes |
|---|---|---|---|
| [law](https://www.onetonline.org/link/summary/23-1011.00) | yes | Bachelor's degree → Professional law degree → Bar examination or vocational training | Law is an undergraduate LLB in the UK, Bangladesh and Malaysia, but a postgraduate JD in the US. |
| [criminal justice](https://www.onetonline.org/link/summary/33-3051.00) | yes | Secondary school certificate → Police academy or recruit training → Bachelor's degree | Studying criminal justice is not the same as studying law. |
| [medicine](https://www.onetonline.org/link/summary/29-1215.00) | yes | Medical degree → Internship or foundation training → Specialty residency → Licensing examination | MBBS, MBChB and MD name the first medical qualification in different countries. |
| [nursing](https://www.onetonline.org/link/summary/29-1141.00) | yes | Diploma, associate or bachelor's degree in nursing → Supervised clinical practice → Licensing examination | Registered Nurse, Staff Nurse and Enrolled Nurse mean different levels in different countries. |
| [pharmacy](https://www.onetonline.org/link/summary/29-1051.00) | yes | Pharmacy degree → Pre-registration training or internship → Licensing examination | A BPharm qualifies pharmacists in some countries, while the US requires a PharmD. |
| [dentistry](https://www.onetonline.org/link/summary/29-1021.00) | yes | Dental degree → Supervised practice → Licensing examination | BDS, DDS and DMD are all first dental qualifications. |
| [physiotherapy](https://www.onetonline.org/link/summary/29-1123.00) | yes | Physiotherapy degree → Clinical placements → Licensing or registration | The US says physical therapist; much of the world says physiotherapist. |
| [veterinary medicine](https://www.onetonline.org/link/summary/29-1131.00) | yes | Veterinary degree → Licensing or registration | DVM is a professional doctorate entered after science study in the US; BVSc is entered from school elsewhere. |
| [psychology](https://www.onetonline.org/link/summary/19-3033.00) | yes | Bachelor's degree in psychology → Master's degree → Doctorate → Supervised practice and licence | Which titles are protected (psychologist, counsellor, therapist) differs by country. |
| [social work](https://www.onetonline.org/link/summary/21-1021.00) | yes | Bachelor's degree in social work → Field placements → Master's degree → Licence or registration | Social work assistant roles often need less than the protected title social worker. |
| [teaching](https://www.onetonline.org/link/summary/25-2021.00) | yes | Bachelor's degree → Teacher training with classroom practice → Teaching licence or certification | BEd, PGCE and state certification are different names for the teaching qualification. |
| [accounting](https://www.onetonline.org/link/summary/13-2011.00) | no | Bachelor's degree in accounting or finance → Professional qualification → Supervised experience | CPA, CA, ACCA and CMA are different professional bodies with different rights. |
| [architecture](https://www.onetonline.org/link/summary/17-1011.00) | yes | Accredited architecture degree → Supervised professional experience → Registration examination | Software architect is unrelated to the protected title architect. |
| [civil engineering](https://www.onetonline.org/link/summary/17-2051.00) | yes | Bachelor's degree in civil engineering → Supervised experience → Professional licence or chartership | BSc, BEng and BTech can all name the engineering degree. |
| [electrical engineering](https://www.onetonline.org/link/summary/17-2071.00) | sometimes (public sign-off only) | Bachelor's degree in electrical engineering → Supervised experience → Professional licence or chartership | An electrical engineer designs systems; an electrician installs them. |
| [mechanical engineering](https://www.onetonline.org/link/summary/17-2141.00) | sometimes (public sign-off only) | Bachelor's degree in mechanical engineering → Supervised experience → Professional licence or chartership | BSc, BEng and BTech can all name the engineering degree. |
| [electrician](https://www.onetonline.org/link/summary/47-2111.00) | yes | Apprenticeship → Trade test or licence | Wireman, electrical fitter and electrician name overlapping trades. |
| [plumbing](https://www.onetonline.org/link/summary/47-2152.00) | yes | Apprenticeship → Trade test or licence | Pipefitter and plumber are separate trades in some countries. |
| [welding](https://www.onetonline.org/link/summary/51-4121.00) | yes | Vocational course or apprenticeship → Welding certification | Certifications follow different standards, such as AWS or ISO. |
| [carpentry](https://www.onetonline.org/link/summary/47-2031.00) | no | Apprenticeship | Joiner and carpenter are distinct trades in the UK. |
| [computer science](https://www.onetonline.org/link/summary/15-1252.00) | no | Diploma or associate degree → Bachelor's degree → Master's degree | Software engineer is a protected title in a few places, such as parts of Canada. |
