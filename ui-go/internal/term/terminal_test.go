package term

import (
	"os"
	"testing"
)

func TestStandaloneEscapeDoesNotConsumeFollowingRune(t *testing.T) {
	readerFile, writerFile, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer readerFile.Close()
	defer writerFile.Close()
	if _, err := writerFile.Write([]byte{27, 'h'}); err != nil {
		t.Fatal(err)
	}
	reader := NewKeyReader(readerFile)
	first, err := reader.ReadKey()
	if err != nil {
		t.Fatal(err)
	}
	second, err := reader.ReadKey()
	if err != nil {
		t.Fatal(err)
	}
	if first.Kind != KeyEscape {
		t.Fatalf("expected escape, got %#v", first)
	}
	if second.Kind != KeyRune || second.Rune != 'h' {
		t.Fatalf("following rune was consumed: %#v", second)
	}
}

func TestArrowSequenceStillDecodesAsOneKey(t *testing.T) {
	readerFile, writerFile, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer readerFile.Close()
	defer writerFile.Close()
	if _, err := writerFile.Write([]byte("\x1b[A")); err != nil {
		t.Fatal(err)
	}
	reader := NewKeyReader(readerFile)
	key, err := reader.ReadKey()
	if err != nil {
		t.Fatal(err)
	}
	if key.Kind != KeyUp {
		t.Fatalf("expected up arrow, got %#v", key)
	}
}
