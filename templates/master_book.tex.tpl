\documentclass[@@PAPER_DOC_OPT@@]{article}
\usepackage[@@PAPER_GEOMETRY@@, top=@@TOP_MM@@mm, bottom=@@BOTTOM_MM@@mm, left=@@LEFT_MM@@mm, right=@@RIGHT_MM@@mm, footskip=@@FOOTSKIP_PT@@pt]{geometry}
\usepackage{fontspec}
\setmainfont{@@MAIN_FONT@@}
\newfontfamily\headingfont{@@HEADING_FONT@@}
\setsansfont{@@FOOTER_FONT@@}
\usepackage{tikz}
\usepackage{fancyhdr}
\usepackage{graphicx}
\usepackage{xcolor}

\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}

@@COLOR_DEFS@@
@@PAGE_BG_HOOK@@

\newif\ifdrawborder
\drawbordertrue
@@BORDER_HOOK@@

\newcounter{recordpage}
\setcounter{recordpage}{@@START_PAGE_MINUS_ONE@@}
@@PAGE_NUM_FORMAT_DEF@@

\newcommand{\SetupPageStyle}[3]{%
  % #1 = show_number (1/0), #2 = step_counter (1/0), #3 = draw_border (1/0)
  \ifnum#2=1 \stepcounter{recordpage}\fi
  \ifnum#3=1 \drawbordertrue\else\drawborderfalse\fi
  \ifnum#1=1 \thispagestyle{fancy}\else\thispagestyle{empty}\fi
}

\newcommand{\CycleCoverPage}[4]{%
  % #1 = title tex, #2 = show_number, #3 = step_counter, #4 = draw_border
  \clearpage
  \SetupPageStyle{#2}{#3}{#4}
  #1
  \null
  \clearpage
}

\newcommand{\BlankBorderPage}[3]{%
  % #1 = show_number, #2 = step_counter, #3 = draw_border
  \clearpage
  \SetupPageStyle{#1}{#2}{#3}
  \null
  \clearpage
}

\newcommand{\IncludeRecordPage}[5]{%
  % #1 = pdf_path, #2 = page_num, #3 = show_number, #4 = step_counter, #5 = draw_border
  \clearpage
  \SetupPageStyle{#3}{#4}{#5}
  \begin{tikzpicture}[remember picture, overlay]
    \node[inner sep=0pt] at (current page.center) {%
      \includegraphics[page=#2]{#1}%
    };
  \end{tikzpicture}%
  \null
  \clearpage
}

\begin{document}
@@HEADER_FOOTER_SETUP@@

@@BODY_PAGES@@

\end{document}
