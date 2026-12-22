"""Folders in folders (20 December): the owner asked for Media > folder > folder
> files, and the model dragged icons for ten turns. Everything happens in a
temporary home folder; Finder is never asked or opened."""

import asyncio
import json
import random
import sys
import time

import pytest

from qwenfall import files, folders
from qwenfall.files import Files, FilesError, about_files, file_request, plain_prompt, plain_request
from brain_host import as_brain_host
from test_background_recovery import client, send

HOME = (
    "Desktop/Math/algebra.txt", "Desktop/Old School/", "Documents/resume.pdf", "Downloads/test video files/Screenshot 1.png",
    "Downloads/test video files/Screenshot 2.png", "Downloads/test video files/.DS_Store", "Downloads/Media/To Run Free/Media/clip.mov",
    "Downloads/Media/IMG_1.jpeg", "Downloads/lab report.pdf", "Downloads/essay.docx", "Downloads/movie.mov",
)  # fmt: skip


@pytest.fixture
def home(tmp_path):
    for name in HOME:
        path = tmp_path / name
        (path if name.endswith("/") else path.parent).mkdir(parents=True, exist_ok=True)
        if not name.endswith("/"):
            path.write_text(name)
    return tmp_path.resolve()


def tree(home):
    return {f"{p.relative_to(home)}{'/' if p.is_dir() else ''}" for p in home.rglob("*")}


def contents(home):
    return sorted(p.read_text() for p in home.rglob("*") if p.is_file() and p.stat().st_size)


def do(home, text, app, last=None):
    steps = file_request(text, app)
    assert steps, "not read"
    work = Files(
        home, finder=lambda s: [home / "Downloads/movie.mov"] if "selection" in s else [home / "Downloads"], last=last
    )
    acts = []
    for step in steps:
        acts.append(work.look_up(step, app == "Finder"))
        work.carry_out(acts[-1])
    return work, acts


# (what is said, what is there afterwards, what is gone)
ASKED = [
    ('So in my downloads file folder I have a folder called test video files. I want you to take all of those files inside of it, all those screenshots, make a new folder and put them inside of that folder, and then move that folder to media, and then put that folder into another folder inside of media.', ['Downloads/Media/test video files/test video files/Screenshot 1.png', 'Downloads/Media/test video files/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('So in my downloads file folder I have a folder called test video files. I want you to take all of those files inside of it, all those screenshots, make a new folder and put them inside of that folder and then move that folder into media and then put that folder into another folder in media', ['Downloads/Media/test video files/test video files/Screenshot 1.png', 'Downloads/Media/test video files/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('So in my downloads file folder I have a folder called test video files. I want you to take all of those files inside of it, all those screenshots, make a new folder and put them inside of that folder. Then move that folder to the media folder. And then put that folder inside another folder inside of media.', ['Downloads/Media/test video files/test video files/Screenshot 1.png', 'Downloads/Media/test video files/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('So in my downloads file folder I have a folder called test video files. I want you to take all of those files inside of it, all those screenshots, make a new folder and put them inside of that folder and move that folder to media', ['Downloads/Media/test video files/Screenshot 1.png', 'Downloads/Media/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('So in my downloads file folder I have a folder called test video files. I want you to take all of those files inside of it, all those screenshots, make a new folder and put them inside of that folder called Stills and then move that folder to media and then put that folder into another folder called Tests inside of media', ['Downloads/Media/Tests/Stills/Screenshot 1.png', 'Downloads/Media/Tests/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Take all the files in the test video files folder, put them in a new folder called Stills, and put that folder in a new folder called Tests in media', ['Downloads/Media/Tests/Stills/Screenshot 1.png', 'Downloads/Media/Tests/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ("There's a folder in my downloads called test video files. Move everything in it into a new folder called Stills in media", ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('I have a folder called test video files in my downloads. Can you put all the files in it into a folder called Stills inside of a folder called Tests inside of media', ['Downloads/Media/Tests/Stills/Screenshot 1.png', 'Downloads/Media/Tests/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('In downloads there is a folder called test video files, take the screenshots in there and put them in a new folder called Stills in media', ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move all the screenshots from the test video files folder into a new folder called Stills inside a new folder called Tests in media', ['Downloads/Media/Tests/Stills/Screenshot 1.png', 'Downloads/Media/Tests/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move all the files in test video files to media/To Run Free', ['Downloads/Media/To Run Free/Screenshot 1.png', 'Downloads/Media/To Run Free/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the test video files folder into a new folder called Tests in media', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Put the test video files folder in a new folder in media', ['Downloads/Media/test video files/test video files/Screenshot 1.png', 'Downloads/Media/test video files/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the test video files folder to media and then put it in a new folder called Tests', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the test video files folder to media and rename it to Stills', ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Make a folder called School in documents and inside of it make a folder called Math and inside of that make a folder called Homework', ['Documents/School/Math/Homework/'], []),
    ('Make a folder called School in documents, inside of that make a folder called Math, and inside of Math make a folder called Homework', ['Documents/School/Math/Homework/'], []),
    ('Make a folder called School in documents with three folders inside of it called Math, Science and English', ['Documents/School/English/', 'Documents/School/Math/', 'Documents/School/Science/'], []),
    ('Create a new folder called School in my documents and put three folders in it: Math, Science, and English', ['Documents/School/English/', 'Documents/School/Math/', 'Documents/School/Science/'], []),
    ('Make a folder called School in documents with folders named Math, Science, and English in it', ['Documents/School/English/', 'Documents/School/Math/', 'Documents/School/Science/'], []),
    ('Make a folder called School in documents. In it, make folders called Math and Science', ['Documents/School/Math/', 'Documents/School/Science/'], []),
    ('Make three folders in documents called Math, Science and English', ['Documents/English/', 'Documents/Math/', 'Documents/Science/'], []),
    ('Make folders called Math, Science and English in documents', ['Documents/English/', 'Documents/Math/', 'Documents/Science/'], []),
    ('Make folders for Math, Science and English in documents', ['Documents/English/', 'Documents/Math/', 'Documents/Science/'], []),
    ('Make a folder called Homework inside a folder called Math inside a folder called School in documents', ['Documents/School/Math/Homework/'], []),
    ('Create a folder called Homework inside of a new folder called Math in documents', ['Documents/Math/Homework/'], []),
    ('Make the folders documents/School/Math/Homework', ['Documents/School/Math/Homework/'], []),
    ('Make a folder called Raw in the To Run Free folder in media', ['Downloads/Media/To Run Free/Raw/'], []),
    ('Make a folder called Shoot in media with folders Raw, Audio and Exports, and inside of Raw make folders called A Cam and B Cam', ['Downloads/Media/Shoot/Audio/', 'Downloads/Media/Shoot/Exports/', 'Downloads/Media/Shoot/Raw/A Cam/', 'Downloads/Media/Shoot/Raw/B Cam/'], []),
    ('Make a folder called Shoot in media and make a folder called Raw inside it and a folder called Audio inside it', ['Downloads/Media/Shoot/Audio/', 'Downloads/Media/Shoot/Raw/'], []),
    ('Make a folder called Calc in documents with folders Week 1 through Week 4', ['Documents/Calc/Week 1/', 'Documents/Calc/Week 2/', 'Documents/Calc/Week 3/', 'Documents/Calc/Week 4/'], []),
    ('Make 4 folders in documents called Week 1 through 4', ['Documents/Week 1/', 'Documents/Week 2/', 'Documents/Week 3/', 'Documents/Week 4/'], []),
    ('Make a folder called School in documents with folders Math and Science, and in each of them make a folder called Homework', ['Documents/School/Math/Homework/', 'Documents/School/Science/Homework/'], []),
    ('Make a folder called School in documents and move the lab report from downloads into it', ['Documents/School/lab report.pdf'], ['Downloads/lab report.pdf']),
    ('Make a folder called School in documents, make a folder called Physics inside it, and move the lab report into Physics', ['Documents/School/Physics/lab report.pdf'], ['Downloads/lab report.pdf']),
    ('Make a folder called School in documents with folders Physics and Math in it, then move the lab report into Physics and the essay into Math', ['Documents/School/Math/essay.docx', 'Documents/School/Physics/lab report.pdf'], ['Downloads/essay.docx', 'Downloads/lab report.pdf']),
    ('Make a text file called notes in documents', ['Documents/notes.txt'], []),
    ('Make a folder called School in documents and make a text file called todo in it', ['Documents/School/todo.txt'], []),
    ('Create a folder called School in documents, inside it a folder called Math, and inside that a text file called todo', ['Documents/School/Math/todo.txt'], []),
    ('Move the To Run Free folder out of media into downloads', ['Downloads/To Run Free/Media/'], ['Downloads/Media/To Run Free/']),
    ('Take everything out of the test video files folder and put it in downloads', ['Downloads/Screenshot 1.png', 'Downloads/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move everything in the test video files folder to downloads', ['Downloads/Screenshot 1.png', 'Downloads/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the Math folder into the Old School folder, then move the Old School folder to documents', ['Documents/Old School/Math/algebra.txt'], []),
    ('Put the lab report and the essay in a new folder called Homework inside a new folder called School in documents', ['Documents/School/Homework/essay.docx', 'Documents/School/Homework/lab report.pdf'], ['Downloads/essay.docx']),
    ('Move the lab report into a folder called Physics inside a folder called School in documents', ['Documents/School/Physics/lab report.pdf'], ['Downloads/lab report.pdf']),
    ('Make a new folder in media called Tests, and put the test video files folder in it', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('In media make a new folder called Tests and put the test video files folder inside', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Group the files in the test video files folder into a new folder called Stills, put that in a new folder called Tests, and move Tests to media', ['Downloads/Media/Tests/Stills/Screenshot 1.png', 'Downloads/Media/Tests/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Okay so I have this folder called test video files in my downloads, can you grab everything inside of it, put it in a new folder named Stills, then put Stills inside of media', ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ("There's a folder called test video files on my downloads. Take all the screenshots in it and make a new folder called Stills with them and move that folder into media", ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('take the files from the test video files folder, create a folder called Stills, put them in there, and move that folder to the media folder', ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Put all the files from test video files into a new folder, name it Stills, and move it into media', ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Can you make a new folder in media and call it Tests and then move the test video files folder into it', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the test video files folder into media, then make a new folder in media called Tests, and move the test video files folder into Tests', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('I want the test video files folder to be inside of a new folder called Tests inside of media', ['Downloads/Media/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Put the test video files folder inside a folder called Tests, inside a folder called Archive, inside media', ['Downloads/Media/Archive/Tests/test video files/Screenshot 1.png', 'Downloads/Media/Archive/Tests/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move all the files in the test video files folder into a folder called Raw inside of a folder called Day 1 inside of a folder called Shoot inside of media', ['Downloads/Media/Shoot/Day 1/Raw/Screenshot 1.png', 'Downloads/Media/Shoot/Day 1/Raw/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Make a folder called Trip in media, with subfolders Day 1, Day 2 and Day 3', ['Downloads/Media/Trip/Day 1/', 'Downloads/Media/Trip/Day 2/', 'Downloads/Media/Trip/Day 3/'], []),
    ('Make a folder called Trip in media with 5 folders inside called Day 1 through Day 5', ['Downloads/Media/Trip/Day 1/', 'Downloads/Media/Trip/Day 2/', 'Downloads/Media/Trip/Day 3/', 'Downloads/Media/Trip/Day 4/', 'Downloads/Media/Trip/Day 5/'], []),
    ('Create a folder named Trip in media and then inside it create Day 1, Day 2 and Day 3 folders', ['Downloads/Media/Trip/Day 1/', 'Downloads/Media/Trip/Day 2/', 'Downloads/Media/Trip/Day 3/'], []),
    ('Create a project folder in media called Trip that has folders for footage, audio and exports', ['Downloads/Media/Trip/audio/', 'Downloads/Media/Trip/exports/', 'Downloads/Media/Trip/footage/'], []),
    ('make a folder in documents called Fall 2026, and in that folder make folders for Calc 3, Physics, and English', ['Documents/Fall 2026/Calc 3/', 'Documents/Fall 2026/English/', 'Documents/Fall 2026/Physics/'], []),
    ('make a folder in documents called Fall 2026 and in that folder make folders for Calc 3 and Physics, each with a folder called Homework', ['Documents/Fall 2026/Calc 3/Homework/', 'Documents/Fall 2026/Physics/Homework/'], []),
    ('make a folder in documents called Fall 2026 with folders Calc 3 and Physics and in each one make folders called Homework and Notes', ['Documents/Fall 2026/Calc 3/Homework/', 'Documents/Fall 2026/Physics/Notes/'], []),
    ('Create folder School in documents, then folder Math in School, then folder Homework in Math', ['Documents/School/Math/Homework/'], []),
    ('Make a folder called A in documents, then a folder called B inside of A, then a folder called C inside of B', ['Documents/A/B/C/'], []),
    ('Make a new folder in documents called A and another one inside it called B', ['Documents/A/B/'], []),
    ('Make a folder called A in documents and another folder inside it called B and another folder inside that called C', ['Documents/A/B/C/'], []),
    ('Make a folder in documents called School, and put a folder called Math in it, and put the lab report in Math', ['Documents/School/Math/lab report.pdf'], ['Downloads/lab report.pdf']),
    ('Make a folder called School in documents and put the lab report and the essay in it', ['Documents/School/essay.docx', 'Documents/School/lab report.pdf'], []),
    ('Make a folder called School in documents, put the lab report in it, then make a folder called Old inside School and put the essay in Old', ['Documents/School/Old/essay.docx', 'Documents/School/lab report.pdf'], []),
    ('Create an empty text file called ideas in the Media folder', ['Downloads/Media/ideas.txt'], []),
    ('Make a file called notes.txt in documents', ['Documents/notes.txt'], []),
    ('Make a markdown file called readme in documents', ['Documents/readme.md'], []),
    ('Make a folder called Novel in documents with text files called Chapter 1 through Chapter 3', ['Documents/Novel/Chapter 1.txt', 'Documents/Novel/Chapter 2.txt', 'Documents/Novel/Chapter 3.txt'], []),
    ('Move the movie file into media, into a new folder called Film', ['Downloads/Media/Film/movie.mov'], []),
    ('Move the movie file to the Media folder inside of To Run Free', ['Downloads/Media/To Run Free/Media/movie.mov'], []),
    ("Take the Media folder that's inside To Run Free and move it to the desktop", ['Desktop/Media/clip.mov'], []),
    ('Move the lab report into documents and rename it to Physics Lab', ['Documents/Physics Lab.pdf'], []),
    ('Move the lab report and the essay into documents and then make a folder called School on my desktop', ['Desktop/School/', 'Documents/essay.docx', 'Documents/lab report.pdf'], []),
    ('Rename the test video files folder to Stills and move it into media', ['Downloads/Media/Stills/Screenshot 1.png', 'Downloads/Media/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Rename the test video files folder to Stills, then put it in a new folder called Tests in media', ['Downloads/Media/Tests/Stills/Screenshot 1.png', 'Downloads/Media/Tests/Stills/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the Math folder from the desktop into documents, then make a folder called Homework inside it', ['Documents/Math/Homework/', 'Documents/Math/algebra.txt'], []),
    ('Make a folder called Film in media. Inside Film make Footage, Audio and Edits. Inside Footage make A Cam and B Cam.', ['Downloads/Media/Film/Audio/', 'Downloads/Media/Film/Edits/', 'Downloads/Media/Film/Footage/A Cam/', 'Downloads/Media/Film/Footage/B Cam/'], []),
    ("Um, so I've got a folder in my downloads that's called test video files, and I want you to take everything that's in there and put it into a new folder called Screens in the media folder", ['Downloads/Media/Screens/Screenshot 1.png', 'Downloads/Media/Screens/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ("In my downloads there's a folder named test video files. Can you move that folder into media and then put it inside another folder called Archive", ['Downloads/Media/Archive/test video files/Screenshot 1.png', 'Downloads/Media/Archive/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('In my downloads I have test video files. Put that folder in media', ['Downloads/Media/test video files/Screenshot 1.png', 'Downloads/Media/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Grab all the screenshots from the test video files folder in downloads and stick them in a new folder called Screens, which should go in media', ['Downloads/Media/Screens/Screenshot 1.png', 'Downloads/Media/Screens/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Create two folders in media, one called Before and one called After', ['Downloads/Media/After/', 'Downloads/Media/Before/'], []),
    ('Create a folder in media called Compare and in it two folders, one called Before and one called After', ['Downloads/Media/Compare/After/', 'Downloads/Media/Compare/Before/'], []),
    ('Make me a folder on the desktop called Budget with a folder for 2025 and a folder for 2026', ['Desktop/Budget/2025/', 'Desktop/Budget/2026/'], []),
    ('Make a folder on my desktop called Budget, then in Budget make a folder called Receipts, then in Receipts make a folder called January', ['Desktop/Budget/Receipts/January/'], []),
    ('Make a Physics folder in documents', ['Documents/Physics/'], []),
    ('Make a Physics folder in documents and a Labs folder inside it', ['Documents/Physics/Labs/'], []),
    ('Make a Physics folder in documents with a Labs folder in it and move the lab report into the Labs folder', ['Documents/Physics/Labs/lab report.pdf'], []),
    ('Set up a folder called Thesis in documents with Drafts, Sources and Figures in it', ['Documents/Thesis/Drafts/', 'Documents/Thesis/Figures/', 'Documents/Thesis/Sources/'], []),
    ('In documents, create a folder called Thesis. Inside Thesis, create folders called Drafts and Sources. Inside Drafts, create a folder called Old.', ['Documents/Thesis/Drafts/Old/', 'Documents/Thesis/Sources/'], []),
    ('Create a new folder inside of media, call it Reel, and put the movie file inside of it', ['Downloads/Media/Reel/movie.mov'], ['Downloads/movie.mov']),
    ('Create a folder called Reel in media, put the movie file in it, and then put the Reel folder in a new folder called Portfolio', ['Downloads/Media/Portfolio/Reel/movie.mov'], []),
    ('Move the movie file and the essay into a new folder called Stuff in documents', ['Documents/Stuff/essay.docx', 'Documents/Stuff/movie.mov'], []),
    ('Put the lab report in documents, the essay on the desktop, and the movie file in media', ['Desktop/essay.docx', 'Documents/lab report.pdf', 'Downloads/Media/movie.mov'], []),
    ('Move the lab report to documents and the essay to the desktop', ['Desktop/essay.docx', 'Documents/lab report.pdf'], []),
    ('Move the movie file two folders deep, into a folder called Film inside a folder called Projects in media', ['Downloads/Media/Projects/Film/movie.mov'], []),
    ('Go to media, make a folder called Film, and move the movie file from downloads into it', ['Downloads/Media/Film/movie.mov'], []),
    ('Open the media folder and create a new folder called Film in there with folders called Raw and Final in it', ['Downloads/Media/Film/Final/', 'Downloads/Media/Film/Raw/'], []),
    ('Move all the PDFs in downloads to a folder called Papers inside documents, and make a folder called Old in Papers', ['Documents/Papers/Old/', 'Documents/Papers/lab report.pdf'], []),
    ('Take the Math folder off my desktop and put it in a folder called School in documents', ['Documents/School/Math/algebra.txt'], ['Desktop/Math/']),
    ('Move Math from the desktop to documents', ['Documents/Math/algebra.txt'], ['Desktop/Math/']),
    ('Make ten folders called Scene 1 to Scene 10 in a new folder called Film in media', ['Downloads/Media/Film/Scene 1/', 'Downloads/Media/Film/Scene 10/', 'Downloads/Media/Film/Scene 2/', 'Downloads/Media/Film/Scene 3/', 'Downloads/Media/Film/Scene 4/', 'Downloads/Media/Film/Scene 5/', 'Downloads/Media/Film/Scene 6/', 'Downloads/Media/Film/Scene 7/', 'Downloads/Media/Film/Scene 8/', 'Downloads/Media/Film/Scene 9/'], []),
    ('Make a folder in media called Film and inside make ten folders numbered 1 to 10', ['Downloads/Media/Film/1/', 'Downloads/Media/Film/10/', 'Downloads/Media/Film/2/', 'Downloads/Media/Film/3/', 'Downloads/Media/Film/4/', 'Downloads/Media/Film/5/', 'Downloads/Media/Film/6/', 'Downloads/Media/Film/7/', 'Downloads/Media/Film/8/', 'Downloads/Media/Film/9/'], []),
    ('Create a folder called Week 1 in documents containing folders called Monday, Tuesday, and Wednesday', ['Documents/Week 1/Monday/', 'Documents/Week 1/Tuesday/', 'Documents/Week 1/Wednesday/'], []),
    ('Create the folders Monday, Tuesday and Wednesday in documents and put a text file called plan in each of them', ['Documents/Monday/plan.txt', 'Documents/Wednesday/plan.txt'], []),
    ('Please make a folder called Taxes in my documents folder, with a subfolder called 2026, and inside 2026 a subfolder called Receipts', ['Documents/Taxes/2026/Receipts/'], []),
    ('Move everything from the test video files folder up into downloads', ['Downloads/Screenshot 1.png'], ['Downloads/test video files/Screenshot 1.png']),
    ("Move the files in test video files into To Run Free's media folder", ['Downloads/Media/To Run Free/Media/Screenshot 1.png'], ['Downloads/test video files/Screenshot 1.png']),
    ("So there's this folder in downloads, it's called test video files, and I need all the files in there to go into a new folder called Frames, and then that folder should go into media", ['Downloads/Media/Frames/Screenshot 1.png', 'Downloads/Media/Frames/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Hey can you take everything in the test video files folder and put it in media in a new folder called Frames', ['Downloads/Media/Frames/Screenshot 1.png', 'Downloads/Media/Frames/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Take the test video files folder, put it in media, and then rename it to Frames', ['Downloads/Media/Frames/Screenshot 1.png', 'Downloads/Media/Frames/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move test video files into media and then create a folder called Old in media and move test video files into Old', ['Downloads/Media/Old/test video files/Screenshot 1.png', 'Downloads/Media/Old/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Make a folder called Frames inside of the test video files folder and move all the screenshots from test video files into it', ['Downloads/test video files/Frames/Screenshot 1.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Inside the test video files folder make two folders called Good and Bad', ['Downloads/test video files/Bad/', 'Downloads/test video files/Good/'], []),
    ('Make a new folder called Clips within the media folder within the To Run Free folder', ['Downloads/Media/To Run Free/Media/Clips/'], []),
    ('Create a folder for my classes called Classes in documents with a folder for each of Math, Science and Art', ['Documents/Classes/Art/', 'Documents/Classes/Math/'], []),
    ('Create a folder called Classes in documents and add Math, Science and Art folders to it', ['Documents/Classes/Art/', 'Documents/Classes/Math/'], []),
    ('Create a folder called Classes in documents, and inside add folders for Math, Science, and Art, and inside each one add a folder for Homework and a folder for Tests', ['Documents/Classes/Art/Tests/', 'Documents/Classes/Math/Homework/'], []),
    ('Make a folder called Classes in documents. Then make a folder called Math in that folder. Then make a folder called Homework in the Math folder.', ['Documents/Classes/Math/Homework/'], []),
    ('Make a folder called Classes in documents, then go into it and make a folder called Math', ['Documents/Classes/Math/'], []),
    ('Go to documents, make a folder called Classes, open it, and make a folder called Math inside', ['Documents/Classes/Math/'], []),
    ('I need a folder called Classes in documents with folders called Math and Art in it', ['Documents/Classes/Art/', 'Documents/Classes/Math/'], []),
    ('I want a new folder in media called Frames with the files from test video files in it', ['Downloads/Media/Frames/Screenshot 1.png', 'Downloads/Media/Frames/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Make a folder called Classes in documents that has a folder called Math that has a folder called Homework', ['Documents/Classes/Math/Homework/'], []),
    ('Make a folder called Classes in documents with a folder called Math in it with a folder called Homework in it', ['Documents/Classes/Math/Homework/'], []),
    ('Put the lab report inside of a folder called Labs, and put that folder inside of a folder called Physics, and put that folder in documents', ['Documents/Physics/Labs/lab report.pdf'], ['Downloads/lab report.pdf']),
    ('Put the lab report in a new folder called Labs in a new folder called Physics in a new folder called School in documents', ['Documents/School/Physics/Labs/lab report.pdf'], ['Downloads/lab report.pdf']),
    ('Move the To Run Free folder into a folder called Films in media, and then move the movie file into To Run Free', ['Downloads/Media/Films/To Run Free/Media/clip.mov', 'Downloads/Media/Films/To Run Free/movie.mov'], []),
    ('Move the movie file into To Run Free and the essay into documents', ['Documents/essay.docx', 'Downloads/Media/To Run Free/movie.mov'], []),
    ('Move the files from test video files into media', ['Downloads/Media/Screenshot 1.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Make a folder called Shoot 12-20 in media with folders A Cam, B Cam, and Sound', ['Downloads/Media/Shoot 12-20/A Cam/', 'Downloads/Media/Shoot 12-20/Sound/'], []),
    ('Make a folder called 2026 in documents with folders for January through March', ['Documents/2026/January/', 'Documents/2026/March/'], []),
    ('Create Documents/Classes/Math/Homework', ['Documents/Classes/Math/Homework/'], []),
    ('Create a folder at documents/Classes/Math called Homework', ['Documents/Classes/Math/Homework/'], []),
    ('make folder Classes in documents and folder Math inside of it and folder Homework inside of that', ['Documents/Classes/Math/Homework/'], []),
    ('Can you make it so that the test video files folder is inside a folder called Archive inside media', ['Downloads/Media/Archive/test video files/Screenshot 1.png', 'Downloads/Media/Archive/test video files/Screenshot 2.png'], ['Downloads/test video files/Screenshot 1.png']),
    ('Move the essay and the lab report to a folder called School on the desktop, then make a folder called Done in School', ['Desktop/School/Done/', 'Desktop/School/essay.docx', 'Desktop/School/lab report.pdf'], []),
]  # fmt: skip


@pytest.mark.parametrize("app", ["Safari", "Finder"])
@pytest.mark.parametrize("text, there, gone", ASKED)
def test_it_ends_up_where_it_was_meant_to(home, app, text, there, gone):
    before, kept = tree(home), contents(home)
    work, _ = do(home, text, app)
    now = tree(home)
    assert not set(there) - now and not set(gone) & now
    assert contents(home) == kept  # nothing lost, nothing replaced
    do(home, "put it back", app, last=work.done())
    assert tree(home) == before


LEFT_ALONE = [
    "Make a new folder in my notes app called Math",
    "Make a playlist called Math and Science",
    "make a list of folders",
    "Make a presentation about folders in folders",
    "Make a file that says hello",
    "Create a Word document called essay in documents",
    "I have a folder called taxes in my documents. What is in it?",
    "I have a folder called taxes in my documents, can you email it to Sarah",
    "Make a folder called Bills in Gmail",
    "put three eggs in it",
    "inside of that make a cake",
    "Make a folder in documents called School and write an essay about it",
    "In the document, make a table with three columns",
    "In Notes make a folder called Math",
    "Make three folders called Math and Science in documents",
    "There is a video called How to Make Folders, play it",
    "Make a text file called notes that says buy milk",
    "Move everything except the PDFs from downloads to documents",
    "Create a python file that sorts numbers",
    "put it in there",
    "Make a reminder and a folder for it",
    "Make three rows in the table called A, B and C",
    "create a folder called Work in Outlook and move the email there",
    "Make a group called Family in Messages",
    "Add a task called Homework inside my school list",
    "Create a new tab and inside it open YouTube",
    "make a drawing with a house in it",
    "Make a new document and put my name in it",
    "create an event called Lab in my calendar",
    "Make a shared folder in Google Drive called Team",
    "Move the meeting to Friday and the call to Monday",
    "Move the window to the left and the other one to the right",
    "Put the first paragraph into the second",
    "I want the text to be in the middle",
    "Add Math and Science folders to my bookmarks",
    "What's inside the media folder that I made?",
    "How do I make a folder inside a folder?",
    "Can you make folders for me?",
    "Make a file",
    "Make folders",
    "Put this in that",
    "I need a table with three columns called A, B and C",
    "I need a ride to the store and back",
    "Open it and make a copy",
    "Go into settings and make the text bigger",
    "Add milk, eggs and bread to it",
    "Create a class called Math with a method called add",
    "Make the video full screen and the sound louder",
    "Take all the files out of the test video files folder, put them in downloads, and then delete the empty folder in the cloud",
    "Make a folder in my email called Receipts and move the receipts there",
    "put the cursor in the box and the text in bold",
    "Make a new project in Premiere called Film with a sequence in it",
]


@pytest.mark.parametrize("text", LEFT_ALONE)
def test_not_about_folders_on_this_mac(text):
    for app in ("Safari", "Notes", "Finder"):
        assert file_request(text, app) is None


def test_the_owners_request_asks_once_and_says_where_it_went(home):
    """One question, and the files move once: straight to where they end up."""
    _, [act] = do(home, ASKED[0][0], "Finder")
    where = "the new folder \u201ctest video files\u201d in the new folder test video files in Media"
    assert act.question == f"Move 2 files from test video files to {where}"
    assert act.words == f"Moved 2 files to {where}"
    assert len(act.moves) == 2


def test_nothing_is_done_when_a_folder_is_not_there(home):
    before = tree(home)
    for text in (
        "Move all the files in the test video files folder into a new folder called A in a new folder called B in the Zebra folder",
        "Make a folder called A in the Zebra folder with folders called B and C in it",
        "Move the lab report into a folder called A inside the Zebra folder",
    ):
        with pytest.raises(FilesError, match="no folder called"):
            do(home, text, "Finder")
        assert tree(home) == before


def test_what_is_there_already_is_used_and_not_replaced(home):
    (home / "Documents/School/Math").mkdir(parents=True)
    (home / "Documents/School/Math/mine.txt").write_text("mine")
    _, [act] = do(home, "Make a folder called School in documents with folders called Math and Science", "Safari")
    assert (home / "Documents/School/Science").is_dir() and (
        home / "Documents/School/Math/mine.txt"
    ).read_text() == "mine"
    with pytest.raises(FilesError, match="already has"):
        do(home, "Make a folder called School in documents with folders called Math and Science", "Safari")
    (home / "Documents/School/todo.txt").write_text("mine")
    with pytest.raises(FilesError, match="already has"):
        do(home, "Make a text file called todo in the School folder in documents", "Safari")
    assert (home / "Documents/School/todo.txt").read_text() == "mine"


def test_undo_leaves_what_was_put_in_a_new_folder_or_file_since(home):
    work, _ = do(
        home,
        "Make a folder called School in documents with folders Math and Art and a text file called todo in documents",
        "Safari",
    )
    (home / "Documents/School/Math/mine.txt").write_text("mine")
    (home / "Documents/todo.txt").write_text("mine")
    do(home, "undo that", "Safari", last=work.done())
    assert (home / "Documents/School/Math/mine.txt").exists() and (home / "Documents/todo.txt").read_text() == "mine"
    assert not (home / "Documents/School/Art").exists()


def test_never_out_of_the_home_folder_or_hidden(home):
    for text in (
        "Make the folders documents/../../x/y",
        "Make the folders documents/.ssh/y",
        "Make a folder at ../x called y",
        "Move the lab report into a folder called .. inside documents",
    ):
        before = tree(home)
        try:
            do(home, text, "Finder")
        except (FilesError, AssertionError):
            assert tree(home) == before, text
        else:
            made = tree(home) - before
            assert made and all(p.startswith(("Desktop", "Documents", "Downloads")) and "/." not in p for p in made), (
                text
            )
    assert not (home.parent / "x").exists()


NAMES = "Math Science English Art Music Physics Homework Notes Old Drafts Footage Audio Exports Raw Final Monday Receipts".split()


def _some_tree(rnd, depth):
    names = rnd.sample(NAMES, rnd.randint(1, 3))
    return {n: _some_tree(rnd, depth - 1) if depth > 1 and rnd.random() < 0.6 else {} for n in names}


def _paths(tree, above=""):
    return {p for n, kids in tree.items() for p in {f"{above}{n}/"} | _paths(kids, f"{above}{n}/")}


def _list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _said(rnd, tree, root):
    """The tree in words, level by level, each time with other ones."""
    words = [
        rnd.choice(
            [
                f"make a folder called {root} in documents",
                f"create a new folder in my documents called {root}",
                f"in documents make a folder named {root}",
            ]
        )
    ]

    def below(name, kids, first):
        if not kids:
            return
        names = list(kids)
        what = (
            f"a folder called {names[0]}"
            if len(names) == 1
            else rnd.choice(
                [
                    f"folders called {_list(names)}",
                    f"{len(names)} folders called {_list(names)}",
                    f"folders for {_list(names)}",
                ]
            )
        )
        inside = f"inside of {'it' if first and rnd.random() < 0.5 else name}"
        words.append(rnd.choice([f"{inside} make {what}", f"make {what} inside the {name} folder"]))
        for n in names:
            below(n, kids[n], False)

    below(root, tree, True)
    return rnd.choice([" and ", ". ", ", then ", ", and then "]).join(words)


@pytest.mark.parametrize("seed", range(150))
def test_any_tree(home, seed):
    rnd = random.Random(seed)
    # Every name once: "the Math folder" would else be two
    names, want = set(), _some_tree(rnd, 3)

    def once(tree):
        return {n: once(kids) for n, kids in tree.items() if not (n in names or names.add(n))}

    want = once(want)
    text = _said(rnd, want, "Project X")
    if len(text) > 700:
        pytest.skip("longer than what is read")
    before = tree(home)
    work, _ = do(home, text, rnd.choice(["Safari", "Finder"]))
    assert tree(home) - before == {"Documents/Project X/"} | {f"Documents/Project X/{p}" for p in _paths(want)}, text
    do(home, "put it back", "Safari", last=work.done())
    assert tree(home) == before


def test_long_or_odd_words_are_read_fast():
    worst = 0.0
    odd = [
        "make a folder called a and " * 25,
        "move a into b and c into d, " * 24,
        "in it, " * 98,
        "a folder in a folder " * 33,
        "make folders called " + "a, " * 220,
        "x " * 340,
    ]
    for text in [*odd, *(a[0] for a in ASKED)]:
        started = time.perf_counter()
        file_request(text[:700], "Finder")
        worst = max(worst, time.perf_counter() - started)
    assert worst < 0.5, worst


def test_limits():
    assert file_request("make folders called Week 1 through 60 in documents", "Safari")[0].paths[-1] == ("Week 60",)
    assert file_request("make folders called Week 1 through 900 in documents", "Safari") is None
    assert folders.plain("scroll down") == "scroll down"
    assert (
        files.file_request(
            "make a folder called A and " + "inside of that make a folder called B and " * 12 + "open it", "Finder"
        )
        is None
    )


@pytest.mark.parametrize(
    "text, command, reads",
    [
        (
            "for school I'd love a Classes folder in documents split up into Math and Art",
            "make a folder called Classes in Documents with folders called Math and Art",
            True,
        ),
        (
            "media needs a new folder Archive",
            "make a folder called Archive in Documents",
            False,
        ),  # Documents was not said
        (
            "wrap the test video files folder in a new folder named Batch 1 in media",
            "make a folder called Batch 1 in Media with folders called test video files",
            False,
        ),
        (
            "give the test video files folder the name Frames and have it live in media",
            "rename the test video files folder to Frames in Media",
            False,
        ),
    ],
)
def test_the_models_wording_of_nested_folders(text, command, reads):
    assert about_files(text)
    assert (plain_request(text, command, "Safari") is not None) == reads


def test_a_card_is_only_spoken_of_when_one_was_said():
    assert "SD card" not in plain_prompt("the stuff in test video files belongs in media")
    assert "copy WHAT from the SD card" in plain_prompt("the clips on my sd card belong in media")


@pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")
def test_in_a_session_it_asks_once_and_no_model_is_used(monkeypatch, home):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(files, "HOME", home)
    monkeypatch.setattr(files, "ask_finder", lambda script: [home / "Downloads"])
    monkeypatch.setattr(files, "show_in_finder", lambda *a, **k: None)

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider = "openrouter:test/none"
            started = time.perf_counter()
            await send(ws, "input.text.append", text=ASKED[0][0])
            async with asyncio.timeout(8):
                while True:
                    e = json.loads(await ws.recv())
                    if e["type"] == "confirm.request":
                        asked = e["data"]["summary"]
                        took = time.perf_counter() - started
                        await send(ws, "confirm.reply", confirm_id=e["data"]["confirm_id"], approved=True)
                    if e["type"] == "task.updated" and e["data"]["state"] == "done":
                        return asked, took, e["data"]["summary"]

    asked, took, summary = asyncio.run(go())
    assert asked.startswith("Move 2 files from test video files") and took < 1
    assert summary.startswith("Moved 2 files") and "put it back" in summary
    assert (home / "Downloads/Media/test video files/test video files/Screenshot 1.png").exists()
