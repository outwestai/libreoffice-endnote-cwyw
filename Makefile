LO := /Applications/LibreOffice.app/Contents/MacOS
EXT_ID := io.github.olgadowns.endnote-cwyw

.PHONY: build install run dev tail-log clean test

build:
	python3 build.py

# unopkg refuses to run while any soffice process holds the user profile lock
install: build
	-pkill -f soffice.bin || pkill -f soffice; sleep 2
	-$(LO)/unopkg remove $(EXT_ID)
	$(LO)/unopkg add -f dist/endnote-cwyw-*.oxt

run:
	open -a LibreOffice --args --writer

dev: install run

tail-log:
	tail -f ~/Library/Application\ Support/endnote-cwyw/enlx.log

test:
	.venv/bin/python -m pytest tests/ -q

clean:
	rm -rf dist
