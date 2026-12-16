import os, glob, tarfile
W = os.getcwd()
for t in sorted(glob.glob(os.path.join(W, '*.tgz'))):
    with tarfile.open(t) as tf:
        tf.extractall(W, filter='data')
fp = os.path.join(W, 'film.py')
exec(compile(open(fp).read(), fp, 'exec'), {'__file__': fp, '__name__': '__main__'})
