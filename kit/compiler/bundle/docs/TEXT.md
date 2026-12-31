# Text 0.1.0

In a project, run portal add-stdlib text@0.1.0 --alias text and import the pinned source package.

    use "pkg:text" as t;
    fn main()->i64{
     let parts:t::Parts=value(t::split_once(" A =b=c","="));
     print(t::lower_ascii(t::trim_ascii(parts.before)));
     print(t::percent_encode(parts.after));return 0;
    }

The code prints ab%3Dc. split_once returns result<Parts> with before and after fields. Use is_ok or propagate failure if uncertain. Missing and empty separators yield distinct errors. Short delimiters are preferred since candidate prefix matches can cost the full delimiter length. For repeated splitting use the linear matcher described in FIELDS.md. trim_ascii trims the ASCII whitespace bytes documented there. lower_ascii changes A through Z only. percent_encode escapes all bytes other than RFC 3986 unreserved ones as uppercase percent triplets, including slash and space. Pass a single component, not a complete URL.

basename(path) returns the bytes after the last slash. stem(path) removes a final extension after the leading dots of the basename. Both accept arbitrary byte strings without looking at the filesystem. Use a short lexical arena per item when processing streams. All functions are Portal source, with no new compiler behavior required for the package.
