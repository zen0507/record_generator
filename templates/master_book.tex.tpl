\documentclass[a4paper]{article}
\usepackage[a4paper, top=@@TOP_MM@@mm, bottom=@@BOTTOM_MM@@mm, left=@@LEFT_MM@@mm, right=@@RIGHT_MM@@mm, footskip=@@FOOTSKIP_PT@@pt]{geometry}
\usepackage{fontspec}
\setmainfont{@@MAIN_FONT@@}
\setsansfont{@@FOOTER_FONT@@}
\usepackage{tikz}
\usepackage{fancyhdr}
\usepackage{graphicx}

\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}

@@BORDER_HOOK@@

\newcommand{\CycleCoverPage}[1]{%
  \clearpage
  \thispagestyle{empty}
  \begin{tikzpicture}[remember picture, overlay]
    \node[anchor=center, font=\fontsize{@@CYCLE_TITLE_PT@@}{42}\selectfont\bfseries] at (current page.center) {CYCLE\ \ #1};
  \end{tikzpicture}%
  \null
  \clearpage
}

\newcommand{\BlankBorderPage}{%
  \clearpage
  \thispagestyle{empty}
  \null
  \clearpage
}

\newcommand{\IncludeUnnumberedPage}[2]{%
  \clearpage
  \thispagestyle{empty}
  \begin{tikzpicture}[remember picture, overlay]
    \node[inner sep=0pt] at (current page.center) {%
      \includegraphics[page=#2]{#1}%
    };
  \end{tikzpicture}%
  \null
  \clearpage
}

\newcounter{recordpage}
\setcounter{recordpage}{0}

\newcommand{\IncludeNumberedPage}[2]{%
  \clearpage
  \stepcounter{recordpage}
  \thispagestyle{fancy}
  \begin{tikzpicture}[remember picture, overlay]
    \node[inner sep=0pt] at (current page.center) {%
      \includegraphics[page=#2]{#1}%
    };
  \end{tikzpicture}%
  \null
  \clearpage
}

\begin{document}
\fancyfoot[C]{{\sffamily\fontsize{@@PAGE_NUM_PT@@}{10}\selectfont \therecordpage}}

@@BODY_PAGES@@

\end{document}
