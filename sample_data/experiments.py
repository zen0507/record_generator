"""Sample Python experiment definition file.

You can pass this file directly to generate.py:
    python generate.py --input sample_data/experiments.py --output output/sample_record.pdf
"""

experiments = [
    {
        "cycle": 1,
        "experiment": 1,
        "title": "STATIC WEBPAGE FOR COLLEGE",
        "date": "18/09/2025",
        "aim": (
            "To develop a static webpage for the college that displays essential information "
            "about the institution. The webpage should include:\n"
            "1. College Name\n"
            "  - Display the name of the college using a main heading placed at the center of the page.\n"
            "2. Vision and Mission\n"
            "  - Present the vision and mission statements of the college using scrolling text.\n"
            "3. About Us Section\n"
            "  - Provide an “About Us” heading.\n"
            "  - Insert an image of the college and place it at the center of the page.\n"
            "  - Add a paragraph describing the college in detail.\n"
            "4. Courses Offered Section\n"
            "  - Include headings for the courses offered.\n"
            "  - Add a paragraph explaining the admission process and seat distribution.\n"
            "  - Provide a table listing the courses, their specializations, and the number of seats available.\n"
            "5. Contact Us Section\n"
            "  - Add a heading for the contact information.\n"
            "  - Provide the complete address for communication.\n"
            "  - Include a link to the official website of the college."
        ),
        "program": "programs/exp1_college.html",
        "outputs": ["outputs/exp1_college.png"],
    },
    {
        "cycle": 2,
        "experiment": 2,
        "title": "MOUSE CLICK EVENTS",
        "date": "23/10/2025",
        "aim": (
            "Develop a web application using JavaScript to change the background color of the webpage "
            "when the following events of the button \"change background color\" occur.\n"
            "a. Double click-background color changed to green.\n"
            "b. Single click-background color changed to red"
        ),
        "program": "programs/exp2_mouse.html",
        "outputs": [
            {
                "path": "outputs/exp2_red.png",
                "caption": "Single-click: Red Color",
                "caption_position": "below",
            },
            {
                "path": "outputs/exp2_green.png",
                "caption": "Double-click: Green Color",
                "caption_position": "below",
            },
        ],
    },
]
