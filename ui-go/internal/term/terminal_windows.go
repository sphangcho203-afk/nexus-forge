//go:build windows

package term

import (
	"fmt"
	"syscall"
	"time"
	"unsafe"
)

const (
	stdInputHandle                  = ^uintptr(9)
	stdOutputHandle                 = ^uintptr(10)
	enableProcessedInput            = 0x0001
	enableWindowInput               = 0x0008
	enableVirtualTerminalInput      = 0x0200
	enableProcessedOutput           = 0x0001
	enableVirtualTerminalProcessing = 0x0004
	disableNewlineAutoReturn        = 0x0008
	waitObject0                     = 0x00000000
	waitTimeout                     = 0x00000102
)

var (
	kernel32                       = syscall.NewLazyDLL("kernel32.dll")
	procGetStdHandle               = kernel32.NewProc("GetStdHandle")
	procGetConsoleMode             = kernel32.NewProc("GetConsoleMode")
	procSetConsoleMode             = kernel32.NewProc("SetConsoleMode")
	procGetConsoleScreenBufferInfo = kernel32.NewProc("GetConsoleScreenBufferInfo")
	procWaitForSingleObject        = kernel32.NewProc("WaitForSingleObject")
)

type Terminal struct {
	inputHandle  uintptr
	outputHandle uintptr
	inputMode    uint32
	outputMode   uint32
}

type coord struct {
	x int16
	y int16
}

type smallRect struct {
	left   int16
	top    int16
	right  int16
	bottom int16
}

type consoleScreenBufferInfo struct {
	size              coord
	cursorPosition    coord
	attributes        uint16
	window            smallRect
	maximumWindowSize coord
}

func stdHandle(id uintptr) (uintptr, error) {
	handle, _, callErr := procGetStdHandle.Call(id)
	if handle == 0 || handle == ^uintptr(0) {
		return 0, fmt.Errorf("GetStdHandle: %w", callErr)
	}
	return handle, nil
}

func getConsoleMode(handle uintptr) (uint32, error) {
	var mode uint32
	ok, _, callErr := procGetConsoleMode.Call(handle, uintptr(unsafe.Pointer(&mode)))
	if ok == 0 {
		return 0, fmt.Errorf("GetConsoleMode: %w", callErr)
	}
	return mode, nil
}

func setConsoleMode(handle uintptr, mode uint32) error {
	ok, _, callErr := procSetConsoleMode.Call(handle, uintptr(mode))
	if ok == 0 {
		return fmt.Errorf("SetConsoleMode: %w", callErr)
	}
	return nil
}

func EnterRaw() (*Terminal, error) {
	input, err := stdHandle(stdInputHandle)
	if err != nil {
		return nil, err
	}
	output, err := stdHandle(stdOutputHandle)
	if err != nil {
		return nil, err
	}
	inputMode, err := getConsoleMode(input)
	if err != nil {
		return nil, err
	}
	outputMode, err := getConsoleMode(output)
	if err != nil {
		return nil, err
	}
	rawInput := (inputMode | enableWindowInput | enableVirtualTerminalInput) &^ uint32(enableProcessedInput|0x0002|0x0004)
	if err := setConsoleMode(input, rawInput); err != nil {
		return nil, err
	}
	rawOutput := outputMode | enableProcessedOutput | enableVirtualTerminalProcessing | disableNewlineAutoReturn
	if err := setConsoleMode(output, rawOutput); err != nil {
		_ = setConsoleMode(input, inputMode)
		return nil, err
	}
	return &Terminal{inputHandle: input, outputHandle: output, inputMode: inputMode, outputMode: outputMode}, nil
}

func (t *Terminal) Restore() {
	if t == nil {
		return
	}
	_ = setConsoleMode(t.inputHandle, t.inputMode)
	_ = setConsoleMode(t.outputHandle, t.outputMode)
}

func Size() (width, height int) {
	output, err := stdHandle(stdOutputHandle)
	if err != nil {
		return 80, 24
	}
	var info consoleScreenBufferInfo
	ok, _, _ := procGetConsoleScreenBufferInfo.Call(output, uintptr(unsafe.Pointer(&info)))
	if ok == 0 {
		return 80, 24
	}
	width = int(info.window.right-info.window.left) + 1
	height = int(info.window.bottom-info.window.top) + 1
	if width < 20 || height < 8 {
		return 80, 24
	}
	return width, height
}

func fdReady(_ int, timeout time.Duration) (bool, error) {
	input, err := stdHandle(stdInputHandle)
	if err != nil {
		return false, err
	}
	milliseconds := uint32(timeout / time.Millisecond)
	result, _, callErr := procWaitForSingleObject.Call(input, uintptr(milliseconds))
	switch result {
	case waitObject0:
		return true, nil
	case waitTimeout:
		return false, nil
	default:
		return false, fmt.Errorf("WaitForSingleObject: %w", callErr)
	}
}
