package term

import (
	"bufio"
	"errors"
	"fmt"
	"io"
	"os"
	"time"
	"unicode/utf8"
)

type KeyKind int

const (
	KeyRune KeyKind = iota
	KeyEnter
	KeyBackspace
	KeyEscape
	KeyUp
	KeyDown
	KeyLeft
	KeyRight
	KeyPageUp
	KeyPageDown
	KeyHome
	KeyEnd
	KeyCtrlC
	KeyTab
	KeyUnknown
)

type Key struct {
	Kind KeyKind
	Rune rune
	Raw  string
}

func EnterAltScreen(w io.Writer) {
	fmt.Fprint(w, "\x1b[?1049h\x1b[?25l\x1b[?7h\x1b[2J\x1b[H")
}

func LeaveAltScreen(w io.Writer) {
	fmt.Fprint(w, "\x1b[?25h\x1b[?1049l")
}

type KeyReader struct {
	reader *bufio.Reader
	fd     int
}

func NewKeyReader(file *os.File) *KeyReader {
	return &KeyReader{reader: bufio.NewReaderSize(file, 4096), fd: int(file.Fd())}
}

func (r *KeyReader) ReadKey() (Key, error) {
	first, err := r.reader.ReadByte()
	if err != nil {
		return Key{}, err
	}
	switch first {
	case 3:
		return Key{Kind: KeyCtrlC, Raw: "ctrl+c"}, nil
	case 9:
		return Key{Kind: KeyTab, Raw: "tab"}, nil
	case 10, 13:
		return Key{Kind: KeyEnter, Raw: "enter"}, nil
	case 8, 127:
		return Key{Kind: KeyBackspace, Raw: "backspace"}, nil
	case 27:
		return r.readEscape()
	}
	if first < utf8.RuneSelf {
		if first >= 32 {
			return Key{Kind: KeyRune, Rune: rune(first), Raw: string(first)}, nil
		}
		return Key{Kind: KeyUnknown, Raw: fmt.Sprintf("0x%02x", first)}, nil
	}
	if err := r.reader.UnreadByte(); err != nil {
		return Key{}, err
	}
	rn, _, err := r.reader.ReadRune()
	if err != nil {
		return Key{}, err
	}
	return Key{Kind: KeyRune, Rune: rn, Raw: string(rn)}, nil
}

func (r *KeyReader) readEscape() (Key, error) {
	if r.reader.Buffered() == 0 {
		ready, err := fdReady(r.fd, 35*time.Millisecond)
		if err != nil {
			return Key{}, err
		}
		if !ready {
			return Key{Kind: KeyEscape, Raw: "esc"}, nil
		}
	}
	next, err := r.reader.ReadByte()
	if err != nil {
		if errors.Is(err, io.EOF) {
			return Key{Kind: KeyEscape, Raw: "esc"}, nil
		}
		return Key{}, err
	}
	if next != '[' && next != 'O' {
		if next == 10 || next == 13 {
			return Key{Kind: KeyEnter, Raw: "alt+enter"}, nil
		}
		if err := r.reader.UnreadByte(); err != nil {
			return Key{}, err
		}
		return Key{Kind: KeyEscape, Raw: "esc"}, nil
	}
	sequence := []byte{27, next}
	for len(sequence) < 8 {
		if r.reader.Buffered() == 0 {
			ready, err := fdReady(r.fd, 20*time.Millisecond)
			if err != nil || !ready {
				break
			}
		}
		b, err := r.reader.ReadByte()
		if err != nil {
			break
		}
		sequence = append(sequence, b)
		if (b >= 'A' && b <= 'Z') || b == '~' {
			break
		}
	}
	raw := string(sequence)
	switch raw {
	case "\x1b[A", "\x1bOA":
		return Key{Kind: KeyUp, Raw: raw}, nil
	case "\x1b[B", "\x1bOB":
		return Key{Kind: KeyDown, Raw: raw}, nil
	case "\x1b[C", "\x1bOC":
		return Key{Kind: KeyRight, Raw: raw}, nil
	case "\x1b[D", "\x1bOD":
		return Key{Kind: KeyLeft, Raw: raw}, nil
	case "\x1b[5~":
		return Key{Kind: KeyPageUp, Raw: raw}, nil
	case "\x1b[6~":
		return Key{Kind: KeyPageDown, Raw: raw}, nil
	case "\x1b[H", "\x1bOH", "\x1b[1~", "\x1b[7~":
		return Key{Kind: KeyHome, Raw: raw}, nil
	case "\x1b[F", "\x1bOF", "\x1b[4~", "\x1b[8~":
		return Key{Kind: KeyEnd, Raw: raw}, nil
	default:
		return Key{Kind: KeyUnknown, Raw: raw}, nil
	}
}
