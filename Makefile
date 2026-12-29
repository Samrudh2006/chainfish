.PHONY: test measure custody clean
test:
	python3 -m unittest discover -s tests -v

measure:
	python3 eval/run.py

custody:
	python3 eval/custody.py

clean:
	rm -rf build dist *.egg-info case-*
