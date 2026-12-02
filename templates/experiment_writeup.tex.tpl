\documentclass[a4paper]{article}
@@PREAMBLE_COMMON@@

\pagestyle{empty}

\begin{document}
\noindent{\fontsize{@@META_PT@@}{16}\selectfont Lab Cycle: @@CYCLE@@@@DATE_BLOCK@@}\par
\noindent{\fontsize{@@META_PT@@}{16}\selectfont Experiment: @@EXPERIMENT_NUM@@}\par
\vspace{8pt}
\begin{center}
  {\fontsize{@@EXP_TITLE_PT@@}{20}\selectfont\bfseries @@TITLE@@}
\end{center}
\vspace{6pt}

\noindent{\fontsize{@@SECTION_HEADING_PT@@}{18}\selectfont\bfseries AIM:}\par
\vspace{2pt}
@@AIM_CONTENT@@

\vspace{8pt}
\noindent{\fontsize{@@SECTION_HEADING_PT@@}{18}\selectfont\bfseries SOURCE CODE:}\par
\vspace{2pt}
@@CODE_BLOCKS@@

\par\vspace{10pt plus 1fill}
\noindent\begin{minipage}{\textwidth}
  \noindent{\fontsize{@@SECTION_HEADING_PT@@}{18}\selectfont\bfseries RESULT:}\par
  \vspace{2pt}
  \noindent\hspace*{@@RESULT_INDENT_IN@@in}\parbox[t]{\dimexpr\textwidth-@@RESULT_INDENT_IN@@in\relax}{%
    \raggedright\fontsize{@@RESULT_PT@@}{@@RESULT_LEADING_PT@@}\selectfont @@RESULT_TEXT@@
  }
\end{minipage}
\end{document}
